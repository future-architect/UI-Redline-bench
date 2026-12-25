"""LLM-as-a-judge evaluation of a real-world prediction with Gemini 2.5 Pro (Google GenAI SDK)."""
import argparse
import sys
from pathlib import Path

from google.genai import types

import rw_utils
from judge_prompts import SYSTEM_PROMPT_SOFT_GROUND_TRUTH_DIFF as SYSTEM_PROMPT
from llm_utils import get_gemini_client

DEFAULT_MODEL = "gemini-2.5-pro"

SCORE_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "score": {"type": "integer", "description": "Score must be 0, 1, or 2."},
    },
    "required": ["reasoning", "score"],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rw_utils.add_judge_args(parser, DEFAULT_MODEL)
    args = parser.parse_args()
    if rw_utils.no_prediction(args.pred_dir, args.output):
        return

    contents = [
        rw_utils.build_judge_text(args.entry_dir, args.pred_dir),
        types.Part.from_bytes(data=Path(args.image).read_bytes(), mime_type="image/png"),
    ]
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        response_mime_type="application/json",
        response_schema=SCORE_RESPONSE_SCHEMA,
        temperature=1.0,
        seed=42,
        thinking_config=types.ThinkingConfig(thinking_budget=16000),
    )
    client = get_gemini_client()
    error = None
    for attempt in range(3):
        try:
            response = client.models.generate_content(model=args.model, contents=contents, config=config)
            result = rw_utils.parse_json_response(response.text, ["reasoning", "score"])
            rw_utils.write_judge_result(args.output, result)
            return
        except Exception as e:
            error = str(e)
            print(f"[Warning] Attempt {attempt + 1} failed: {e}", file=sys.stderr)
    rw_utils.write_judge_result(args.output, None, error)


if __name__ == "__main__":
    main()
