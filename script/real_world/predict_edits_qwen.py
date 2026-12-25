"""Predict code edits for a real-world entry with Qwen3-VL-32B-Thinking (local vLLM server).

Start the server first: `uv run --project gpu-env bash script/launch_vllm_server.sh`
The endpoint can be changed with the environment variable VLLM_BASE_URL.
"""
import argparse
import os
import time
from pathlib import Path

from openai import OpenAI

import rw_utils
from prompts import EDITS_JSON_SCHEMA, SYSTEM_MESSAGE, build_user_message

DEFAULT_MODEL = "Qwen/Qwen3-VL-32B-Thinking"


def get_response(client, model_name, user_message):
    messages = [{"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": user_message}]
    start = time.monotonic()
    last_error = ""
    for _ in range(3):
        try:
            resp = client.chat.completions.create(
                model=model_name, messages=messages,
                response_format={"type": "json_schema", "json_schema": EDITS_JSON_SCHEMA},
                extra_body={"chat_template_kwargs": {"enable_thinking": True}},
                temperature=1.0, seed=42, max_tokens=30000, stream=False,
            )
            return time.monotonic() - start, resp.choices[0].message.content, None
        except Exception as e:
            last_error = str(e)
            print(f"Retrying due to error: {e}", flush=True)
    return None, None, last_error or "retries exhausted"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    rw_utils.add_common_args(parser, DEFAULT_MODEL)
    args = parser.parse_args()

    entry_dir, output_dir = Path(args.entry_dir), Path(args.output)
    files = rw_utils.load_input_files(entry_dir / "before")
    user_message = build_user_message(files, rw_utils.image_to_data_url(args.image))

    client = OpenAI(base_url=os.environ.get("VLLM_BASE_URL", "http://localhost:8000/v1"),
                    api_key="local", timeout=1200)
    latency, chat_response, err = get_response(client, args.model, user_message)
    if not chat_response:
        rw_utils.save_error(output_dir, err or "empty response")
        return
    rw_utils.save_prediction(output_dir, args.model, entry_dir, files, latency, chat_response)


if __name__ == "__main__":
    main()
