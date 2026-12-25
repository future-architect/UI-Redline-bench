"""LLM-as-a-judge evaluation of a real-world prediction with GPT-5 (Azure OpenAI or OpenAI)."""
import argparse
import sys

import rw_utils
from judge_prompts import SYSTEM_PROMPT_SOFT_GROUND_TRUTH_DIFF as SYSTEM_PROMPT
from llm_utils import get_openai_client

DEFAULT_MODEL = "gpt-5"

SCORE_JSON_SCHEMA = {
    "name": "website_scoring",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "reasoning": {"type": "string"},
            "score": {"type": "integer", "enum": [0, 1, 2]},
        },
        "required": ["reasoning", "score"],
        "additionalProperties": False,
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rw_utils.add_judge_args(parser, DEFAULT_MODEL)
    args = parser.parse_args()
    if rw_utils.no_prediction(args.pred_dir, args.output):
        return

    user_message = [
        {"type": "text", "text": rw_utils.build_judge_text(args.entry_dir, args.pred_dir)},
        {"type": "image_url", "image_url": {"url": rw_utils.image_to_data_url(args.image)}},
    ]
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_message}]
    client = get_openai_client()
    error = None
    for attempt in range(3):
        try:
            resp = client.chat.completions.create(
                model=args.model, messages=messages,
                reasoning_effort="high",
                response_format={"type": "json_schema", "json_schema": SCORE_JSON_SCHEMA},
                temperature=1.0, seed=42,
            )
            result = rw_utils.parse_json_response(resp.choices[0].message.content, ["reasoning", "score"])
            rw_utils.write_judge_result(args.output, result)
            return
        except Exception as e:
            error = str(e)
            print(f"[Warning] Attempt {attempt + 1} failed: {e}", file=sys.stderr)
    rw_utils.write_judge_result(args.output, None, error)


if __name__ == "__main__":
    main()
