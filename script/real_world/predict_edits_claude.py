"""Predict code edits for a real-world entry with Claude Sonnet 4 / Claude Sonnet 5 (AWS Bedrock).

Bedrock cannot enforce a JSON schema, so the schema is embedded in the prompt.
The thinking configuration follows the paper (Appendix D):
  * Claude Sonnet 4: extended thinking with a budget of 16,000 tokens, temperature 1
  * Claude Sonnet 5: adaptive thinking with effort "high" (no temperature)
Model IDs / inference profiles may differ by AWS region; override with --model.
"""
import argparse
import json
import time
from pathlib import Path

import rw_utils
from llm_utils import get_bedrock_client
from prompts import SYSTEM_MESSAGE, build_user_text_with_schema

MODELS = {
    "claude-sonnet-4": "apac.anthropic.claude-sonnet-4-20250514-v1:0",
    "claude-sonnet-5": "global.anthropic.claude-sonnet-5",
}


def thinking_config(model_id: str):
    if "sonnet-5" in model_id:
        return {"thinking": {"type": "adaptive"}, "output_config": {"effort": "high"}}
    return {"temperature": 1, "thinking": {"type": "enabled", "budget_tokens": 16000}}


def get_response(client, model_id, body):
    start = time.monotonic()
    last_error = ""
    for _ in range(3):
        try:
            response = client.invoke_model_with_response_stream(
                modelId=model_id, contentType="application/json",
                accept="application/json", body=json.dumps(body))
            answer = ""
            for event in response["body"]:
                chunk = json.loads(event["chunk"]["bytes"])
                if chunk["type"] == "content_block_delta":
                    answer += chunk["delta"].get("text", "")
            return time.monotonic() - start, answer, None
        except Exception as e:
            last_error = str(e)
            print(f"Retrying due to error: {e}", flush=True)
    return None, None, last_error or "retries exhausted"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    rw_utils.add_common_args(parser, "claude-sonnet-4")
    args = parser.parse_args()
    model_id = MODELS.get(args.model, args.model)

    entry_dir, output_dir = Path(args.entry_dir), Path(args.output)
    files = rw_utils.load_input_files(entry_dir / "before")
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 20000,
        **thinking_config(model_id),
        "system": SYSTEM_MESSAGE,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": rw_utils.image_to_base64(args.image)}},
                {"type": "text", "text": build_user_text_with_schema(files)},
            ],
        }],
    }

    latency, chat_response, err = get_response(get_bedrock_client(), model_id, body)
    if not chat_response:
        rw_utils.save_error(output_dir, err or "empty response")
        return
    rw_utils.save_prediction(output_dir, model_id, entry_dir, files, latency, chat_response)


if __name__ == "__main__":
    main()
