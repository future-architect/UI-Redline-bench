"""LLM-as-a-judge evaluation with Claude Sonnet 4 (AWS Bedrock).

Same prompt and command-line interface as `llm_eval.py` (GPT-5 judge).
Bedrock does not enforce a JSON schema, so the schema is appended to the prompt.
"""
import argparse
import base64
import json
import os
import sys
import time
from mimetypes import guess_type
from typing import Any, Dict, Optional

from llm_eval import SYSTEM_PROMPT, USER_PROMPT
from llm_utils import get_bedrock_client

DEFAULT_MODEL = "apac.anthropic.claude-sonnet-4-20250514-v1:0"

SCORE_JSON_SCHEMA_TEXT = """{
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "score": {"type": "integer", "description": "Score must be 0, 1, or 2."}
    },
    "required": ["reasoning", "score"]
}
"""


def clean_json_string(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1:
            text = text[start:end + 1]
    return text


def evaluate_prediction(client, model_name: str, org_html: str, org_css: str, ref_html: str,
                        ref_css: str, pred_html: str, pred_css: str,
                        image_path: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image file not found: {image_path}")
    mime_type, _ = guess_type(image_path)
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    text = USER_PROMPT.format(
        INSERT_ORIGINAL_HTML=org_html,
        INSERT_ORIGINAL_CSS=org_css,
        INSERT_GROUND_TRUTH_HTML=ref_html,
        INSERT_GROUND_TRUTH_CSS=ref_css,
        INSERT_MODEL_PREDICTION_HTML=pred_html,
        INSERT_MODEL_PREDICTION_CSS=pred_css,
    )
    text += (
        "\n\nOutput strictly the JSON object only based on the schema below. "
        "Do not include any conversational text, markdown formatting, or explanations. "
        "The output must start with { and end with }\n\n"
        f"```json\n{SCORE_JSON_SCHEMA_TEXT}```\n"
    )
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 20000,
        "temperature": 1,
        "thinking": {"type": "enabled", "budget_tokens": 16000},
        "system": SYSTEM_PROMPT,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64",
                                             "media_type": mime_type or "image/png",
                                             "data": image_b64}},
                {"type": "text", "text": text},
            ],
        }],
    }

    for attempt in range(3):
        try:
            response = client.invoke_model(
                modelId=model_name, contentType="application/json",
                accept="application/json", body=json.dumps(body))
            response_body = json.loads(response["body"].read())
            answer = "".join(b.get("text", "") for b in response_body.get("content", [])
                             if b.get("type") == "text")
            return json.loads(clean_json_string(answer), strict=False)
        except Exception as e:
            print(f"[Warning] Attempt {attempt + 1} failed: {e}", file=sys.stderr)
            time.sleep(2)
    print("[Error] Failed to get response after retries.", file=sys.stderr)
    return None


def main():
    parser = argparse.ArgumentParser(description="Evaluate UI code generation with a Claude judge (Bedrock).")
    parser.add_argument("--org_html", required=True, help="Path to original HTML file")
    parser.add_argument("--org_css", required=True, help="Path to original CSS file")
    parser.add_argument("--ref_html", required=True, help="Path to reference (ground truth) HTML file")
    parser.add_argument("--ref_css", required=True, help="Path to reference (ground truth) CSS file")
    parser.add_argument("--pred_html", required=True, help="Path to predicted HTML file")
    parser.add_argument("--pred_css", required=True, help="Path to predicted CSS file")
    parser.add_argument("--image", required=True, help="Path to instruction image file")
    parser.add_argument("--output", required=True, help="Path to output JSON file")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Bedrock model ID / inference profile")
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

    result = evaluate_prediction(get_bedrock_client(), args.model, image_path=args.image, **codes)
    with open(args.output, "w", encoding="utf-8") as f:
        if result:
            f.write(json.dumps(result) + "\n")
        else:
            f.write(json.dumps({"reasoning": "connection_error", "score": "-"}) + "\n")


if __name__ == "__main__":
    main()
