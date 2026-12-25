"""Predict code edits for a real-world entry with GPT-5 / GPT-5.4 (Azure OpenAI or OpenAI)."""
import argparse
import time
from pathlib import Path

import rw_utils
from llm_utils import get_openai_client
from prompts import EDITS_JSON_SCHEMA, SYSTEM_MESSAGE, build_user_message

DEFAULT_MODEL = "gpt-5"  # also used with --model gpt-5.4


def get_response(client, model_name, user_message):
    messages = [{"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": user_message}]
    start = time.monotonic()
    last_error = ""
    for _ in range(3):
        try:
            stream = client.chat.completions.create(
                model=model_name, messages=messages,
                reasoning_effort="high",
                response_format={"type": "json_schema", "json_schema": EDITS_JSON_SCHEMA},
                temperature=1.0, seed=42, stream=True,
            )
            output = ""
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                    output += chunk.choices[0].delta.content
            return time.monotonic() - start, output, None
        except Exception as e:
            last_error = str(e)
            print(f"Retrying due to error: {e}", flush=True)
    return None, None, last_error or "retries exhausted"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rw_utils.add_common_args(parser, DEFAULT_MODEL)
    args = parser.parse_args()

    entry_dir, output_dir = Path(args.entry_dir), Path(args.output)
    files = rw_utils.load_input_files(entry_dir / "before")
    user_message = build_user_message(files, rw_utils.image_to_data_url(args.image))

    latency, chat_response, err = get_response(get_openai_client(), args.model, user_message)
    if not chat_response:
        rw_utils.save_error(output_dir, err or "empty response")
        return
    rw_utils.save_prediction(output_dir, args.model, entry_dir, files, latency, chat_response)


if __name__ == "__main__":
    main()
