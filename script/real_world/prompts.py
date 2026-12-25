"""Prompts and JSON schema for the edit-replacement setting (real-world subset).

The model receives all text files of the original website (each under a
"===== FILE: <path> =====" header) and the annotated image, and outputs only
the edits as a list of {file_name, old_string, new_string}.
"""

# Each edit = target file + verbatim text to replace (old_string) + replacement (new_string).
EDITS_JSON_SCHEMA = {
    "name": "code_edits",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "edits": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "file_name": {
                            "type": "string",
                            "description": "Relative path of the file to edit, matching one of the input FILE headers.",
                        },
                        "old_string": {
                            "type": "string",
                            "description": "The text to replace: a verbatim, contiguous snippet that appears exactly once in that file (whitespace and newlines copied as-is).",
                        },
                        "new_string": {
                            "type": "string",
                            "description": "The replacement text for old_string (empty string to delete).",
                        },
                    },
                    "required": ["file_name", "old_string", "new_string"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["edits"],
        "additionalProperties": False,
    },
}

SYSTEM_MESSAGE = "You are an AI assistant who supports various software development tasks."

# Template for presenting one file
_FILE_BLOCK = "===== FILE: {relpath} =====\n```{lang}\n{content}\n```\n"

_EXT_LANG = {
    ".html": "html", ".htm": "html",
    ".css": "css",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".json": "json",
}


def _lang_for(relpath: str) -> str:
    dot = relpath.rfind(".")
    ext = relpath[dot:].lower() if dot != -1 else ""
    return _EXT_LANG.get(ext, "")


def build_files_block(files):
    """files: list of (relpath, content) -> concatenated text block."""
    return "\n".join(
        _FILE_BLOCK.format(relpath=rp, lang=_lang_for(rp), content=code)
        for rp, code in files
    )


INSTRUCTION_TEXT = """You will be provided with the source code of a website, split across multiple files (each shown under a "===== FILE: <path> =====" header), along with an image of the rendered website that has handwritten modification instructions drawn on it. Apply the modification instructions and output ONLY the edits needed, not the full files.

Represent each edit as an object with:
- "file_name": the relative path of the file to edit, exactly matching one of the FILE headers above.
- "old_string": a verbatim, contiguous snippet copied from that file that uniquely identifies the location to change. Copy it exactly, including indentation and whitespace. Include just enough surrounding context to be unique in that file. Do NOT include the "FILE" header, line numbers, or code-fence markers.
- "new_string": the text that replaces old_string. Use an empty string to delete. To insert, set old_string to a unique anchor and new_string to that anchor plus the inserted text.

Only include edits that are actually required by the instructions in the image. Do not reformat or change unrelated code. Output must be valid JSON matching the schema.

{files_block}
"""


def build_user_message(files, image_base64_url):
    """Build the multimodal user message (text + image) for OpenAI-compatible APIs."""
    text = INSTRUCTION_TEXT.format(files_block=build_files_block(files))
    return [
        {"type": "text", "text": text},
        {"type": "image_url", "image_url": {"url": image_base64_url}},
    ]


# For APIs that cannot enforce a JSON schema via response_format (e.g., Claude on Bedrock),
# the schema is appended to the end of the prompt.
_SCHEMA_SUFFIX = """
Output strictly the JSON object only based on the schema below. Do not include any conversational text, markdown formatting, or explanations. The output must start with {{ and end with }}

```json
{schema}
```
"""


def build_user_text_with_schema(files):
    """Prompt text with the schema embedded (for Claude on Bedrock)."""
    import json as _json
    text = INSTRUCTION_TEXT.format(files_block=build_files_block(files))
    return text + _SCHEMA_SUFFIX.format(
        schema=_json.dumps(EDITS_JSON_SCHEMA["schema"], indent=2))
