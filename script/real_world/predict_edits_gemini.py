"""Predict code edits for a real-world entry with Gemini 2.5 Pro / Gemini 3.1 Pro (Google GenAI SDK)."""
import argparse
import copy
import time
from pathlib import Path

from google.genai import types

import rw_utils
from llm_utils import get_gemini_client
from prompts import EDITS_JSON_SCHEMA, INSTRUCTION_TEXT, SYSTEM_MESSAGE, build_files_block

DEFAULT_MODEL = "gemini-2.5-pro"  # also used with --model gemini-3.1-pro-preview


def _strip_additional_properties(schema):
    """Remove `additionalProperties` recursively (not supported by Gemini response_schema)."""
    if isinstance(schema, dict):
        return {k: _strip_additional_properties(v) for k, v in schema.items() if k != "additionalProperties"}
    if isinstance(schema, list):
        return [_strip_additional_properties(v) for v in schema]
    return schema


GEMINI_RESPONSE_SCHEMA = _strip_additional_properties(copy.deepcopy(EDITS_JSON_SCHEMA["schema"]))


def get_response(client, model_name, contents):
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_MESSAGE,
        response_mime_type="application/json",
        response_schema=GEMINI_RESPONSE_SCHEMA,
        temperature=1,
        seed=42,
        thinking_config=types.ThinkingConfig(thinking_budget=16000),
    )
    start = time.monotonic()
    last_error = ""
    for _ in range(3):
        try:
            response = client.models.generate_content(model=model_name, contents=contents, config=config)
            return time.monotonic() - start, response.text, None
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
    image = types.Part.from_bytes(data=Path(args.image).read_bytes(), mime_type="image/png")
    contents = [INSTRUCTION_TEXT.format(files_block=build_files_block(files)), image]

    latency, chat_response, err = get_response(get_gemini_client(), args.model, contents)
    if not chat_response:
        rw_utils.save_error(output_dir, err or "empty response")
        return
    rw_utils.save_prediction(output_dir, args.model, entry_dir, files, latency, chat_response)


if __name__ == "__main__":
    main()
