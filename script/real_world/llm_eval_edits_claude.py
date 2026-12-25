"""LLM-as-a-judge evaluation of a real-world prediction with Claude Sonnet 4 (AWS Bedrock).

Bedrock cannot enforce a JSON schema, so the schema is appended to the prompt.
"""
import argparse
import json
import sys

import rw_utils
from judge_prompts import SYSTEM_PROMPT_SOFT_GROUND_TRUTH_DIFF as SYSTEM_PROMPT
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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    rw_utils.add_judge_args(parser, DEFAULT_MODEL)
    args = parser.parse_args()
    if rw_utils.no_prediction(args.pred_dir, args.output):
        return

    text = rw_utils.build_judge_text(args.entry_dir, args.pred_dir)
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
                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": rw_utils.image_to_base64(args.image)}},
                {"type": "text", "text": text},
            ],
        }],
    }
    client = get_bedrock_client()
    error = None
    for attempt in range(3):
        try:
            response = client.invoke_model_with_response_stream(
                modelId=args.model, contentType="application/json",
                accept="application/json", body=json.dumps(body))
            answer = ""
            for event in response["body"]:
                chunk = json.loads(event["chunk"]["bytes"])
                if chunk["type"] == "content_block_delta":
                    answer += chunk["delta"].get("text", "")
            result = rw_utils.parse_json_response(answer, ["reasoning", "score"])
            rw_utils.write_judge_result(args.output, result)
            return
        except Exception as e:
            error = str(e)
            print(f"[Warning] Attempt {attempt + 1} failed: {e}", file=sys.stderr)
    rw_utils.write_judge_result(args.output, None, error)


if __name__ == "__main__":
    main()
