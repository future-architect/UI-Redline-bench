"""LLM-as-a-judge evaluation with Gemini 2.5 Pro (Google GenAI SDK).

Same prompt and command-line interface as `llm_eval.py` (GPT-5 judge).
"""
import argparse
import json
import os
import sys
import time
from mimetypes import guess_type
from pathlib import Path
from typing import Any, Dict, Optional

from google.genai import types

from llm_eval import SYSTEM_PROMPT, USER_PROMPT
from llm_utils import get_gemini_client

DEFAULT_MODEL = "gemini-2.5-pro"

# Gemini response schema (no strict / additionalProperties; the score range is given in text)
SCORE_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "score": {"type": "integer", "description": "Score must be 0, 1, or 2."},
    },
    "required": ["reasoning", "score"],
}


def evaluate_prediction(client, model_name: str, org_html: str, org_css: str, ref_html: str,
                        ref_css: str, pred_html: str, pred_css: str,
                        image_path: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image file not found: {image_path}")
    mime_type, _ = guess_type(image_path)
    image = types.Part.from_bytes(data=Path(image_path).read_bytes(), mime_type=mime_type or "image/png")

    text = USER_PROMPT.format(
        INSERT_ORIGINAL_HTML=org_html,
        INSERT_ORIGINAL_CSS=org_css,
        INSERT_GROUND_TRUTH_HTML=ref_html,
        INSERT_GROUND_TRUTH_CSS=ref_css,
        INSERT_MODEL_PREDICTION_HTML=pred_html,
        INSERT_MODEL_PREDICTION_CSS=pred_css,
    )
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        response_mime_type="application/json",
        response_schema=SCORE_RESPONSE_SCHEMA,
        temperature=1.0,
        seed=42,
        thinking_config=types.ThinkingConfig(thinking_budget=16000),
    )
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=model_name, contents=[text, image], config=config)
            return json.loads(response.text)
        except Exception as e:
            print(f"[Warning] Attempt {attempt + 1} failed: {e}", file=sys.stderr)
            time.sleep(2)
    print("[Error] Failed to get response after retries.", file=sys.stderr)
    return None


def main():
    parser = argparse.ArgumentParser(description="Evaluate UI code generation with a Gemini judge.")
    parser.add_argument("--org_html", required=True, help="Path to original HTML file")
    parser.add_argument("--org_css", required=True, help="Path to original CSS file")
    parser.add_argument("--ref_html", required=True, help="Path to reference (ground truth) HTML file")
    parser.add_argument("--ref_css", required=True, help="Path to reference (ground truth) CSS file")
    parser.add_argument("--pred_html", required=True, help="Path to predicted HTML file")
    parser.add_argument("--pred_css", required=True, help="Path to predicted CSS file")
    parser.add_argument("--image", required=True, help="Path to instruction image file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Gemini model name")
    args = parser.parse_args()

    if not (os.path.exists(args.pred_html) and os.path.exists(args.pred_css)):
        print(f"Prediction files not found: {args.pred_html} or {args.pred_css}")
        with open(args.output, "w") as f:
            f.write(json.dumps({"reasoning": "file_not_found", "score": 0}) + "\n")
        return

    codes = {}
    for key in ("org_html", "org_css", "ref_html", "ref_css", "pred_html", "pred_css"):
        with open(getattr(args, key), "r", encoding="utf-8") as f:
            codes[key] = f.read()

    result = evaluate_prediction(get_gemini_client(), args.model, image_path=args.image, **codes)
    with open(args.output, "w", encoding="utf-8") as f:
        if result:
            f.write(json.dumps(result) + "\n")
        else:
            f.write(json.dumps({"reasoning": "connection_error", "score": "-"}) + "\n")


if __name__ == "__main__":
    main()
