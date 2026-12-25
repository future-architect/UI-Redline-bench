import argparse
import base64
import io
import json
import logging
import os
import sys
import time
from pathlib import Path
from PIL import Image
from typing import Optional, Tuple, Dict, Any

from botocore.exceptions import ClientError, BotoCoreError

from llm_utils import get_bedrock_client

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Claude Sonnet 5: adaptive thinking with effort "high" (no temperature), max 20,000 output tokens.
# The model ID / inference profile may differ by AWS region; override with --model.
DEFAULT_MODEL = "global.anthropic.claude-sonnet-5"
DEFAULT_REGION = os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1")

SYSTEM_PROMPT = "You are an AI assistant who support various software development tasks."
USER_PROMPT_TEMPLATE = (
    "You will be provided with the HTML and CSS code for a website, along with "
    "an image containing modification instructions for the website. "
    "Follow these instructions and output the modified HTML and CSS. \n\n"
    "```html\n{html_code}\n```\n\n"
    "```css\n{css_code}\n```\n\n"
    "Output strictly the JSON object only based on the schema below. "
    "Do not include any conversational text, markdown formatting, or explanations. "
    "The output must start with {{ and end with }}\n\n"
    "```json\n{json_schema}```\n"
)

JSON_SCHEMA_STR = """{
    "type": "object",
    "properties": {
        "html": {
            "type": "object",
            "properties": {"file_name": {"type": "string"}, "code": {"type": "string"}},
            "required": ["file_name", "code"],
            "additionalProperties": False
        },
        "css": {
            "type": "object",
            "properties": {"file_name": {"type": "string"}, "code": {"type": "string"}},
            "required": ["file_name", "code"],
            "additionalProperties": False
        }
    },
    "required": ["html", "css"],
    "additionalProperties": False
}"""


def encode_image(image_input: str | Image.Image) -> str:
    if isinstance(image_input, Image.Image): # PIL Image Object
        buffered = io.BytesIO()
        # Web UI screenshots/redlines are best as PNG to avoid artifacts
        image_input.save(buffered, format="PNG")
        base64_encoded_data = base64.b64encode(buffered.getvalue()).decode('utf-8')
    else: # File Path
        path = Path(image_input)
        if not path.exists():
            raise FileNotFoundError(f"Image file not found: {image_input}")
        with open(path, "rb") as f:
            base64_encoded_data = base64.b64encode(f.read()).decode('utf-8')
    return base64_encoded_data


def save_output(data: Dict[str, Any], output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    for file_type in ["html", "css"]:
        file_info = data.get(file_type, {})
        file_name = file_info.get("file_name")
        code = file_info.get("code")
        if file_name and code:
            file_path = output_dir / file_name
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(code + "\n")
            logger.info(f"Saved {file_type.upper()}: {file_path}")


def clean_json_string(text: str) -> str:
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def call_bedrock_inference(
    client: Any,
    model_name: str,
    body: Dict[str, Any]
) -> Tuple[float, Optional[str]]:
    """
    Calls the Bedrock API (synchronous) and handles the response structure.
    """
    start_time = time.monotonic()
    
    for attempt in range(3):
        try:
            logger.info(f"Inference attempt {attempt + 1} with model {model_name}...")
            
            # Synchronous call
            response = client.invoke_model(
                modelId=model_name,
                contentType='application/json',
                accept='application/json',
                body=json.dumps(body)
            )
            
            # Read and parse body
            response_body = json.loads(response['body'].read())
            
            # Extract content
            # Response structure: {"content": [{"type": "thinking", ...}, {"type": "text", "text": "..."}]}
            final_response = ""
            thinking_content = ""

            for block in response_body.get("content", []):
                if block["type"] == "text":
                    final_response += block.get("text", "")
                elif block["type"] == "thinking":
                    thinking_content += block.get("thinking", "")

            if thinking_content:
                logger.info(f"Thinking process captured ({len(thinking_content)} chars).")

            end_time = time.monotonic()
            latency = end_time - start_time
            return latency, final_response

        except (ClientError, BotoCoreError) as e:
            logger.warning(f"AWS Error: {e}")
            if attempt == 2: break
            time.sleep(2)
        except Exception as e:
            logger.warning(f"Unexpected error: {e}")
            if attempt == 2: break
            time.sleep(1)

    return 0.0, None


def run_inference(
    client: Any, 
    html_code: str, 
    css_code: str,
    image_path: str,
    output_dir: str,
    model_name: str = DEFAULT_MODEL,
):
    image_base64 = encode_image(image_path)
    
    text_prompt = USER_PROMPT_TEMPLATE.format(
        html_code=html_code, 
        css_code=css_code, 
        json_schema=JSON_SCHEMA_STR
    )
    
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 20000,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "high"},
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": image_base64
                        }
                    },
                    {
                        "type": "text",
                        "text": text_prompt
                    }
                ]
            }
        ]
    }

    latency, raw_response = call_bedrock_inference(client, model_name, body)

    if not raw_response:
        logger.error("Inference failed after retries.")
        sys.exit(1)

    logger.info(f"Inference completed in {latency:.2f}s")

    try:
        cleaned_json = clean_json_string(raw_response)
        parsed_data = json.loads(cleaned_json)
        save_output(parsed_data, Path(output_dir))
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON: {e}")
        error_path = Path(output_dir) / "error_response.txt"
        error_path.parent.mkdir(parents=True, exist_ok=True)
        with open(error_path, "w", encoding="utf-8") as f:
            f.write(raw_response)


def process_sample(html_path: str, css_path: str, image_path: str, output_dir: str,
                   model_name: str = DEFAULT_MODEL) -> None:
    client = get_bedrock_client(DEFAULT_REGION)
    try:
        with open(html_path, "r", encoding="utf-8") as f:
            html_code = f.read()
        with open(css_path, "r", encoding="utf-8") as f:
            css_code = f.read()
    except FileNotFoundError as e:
        logger.error(f"Input file not found: {e}")
        sys.exit(1)
    return run_inference(client, html_code, css_code, image_path, output_dir, model_name)


def main():
    parser = argparse.ArgumentParser(description="Run Claude Sonnet 5 (Bedrock) inference to generate UI code.")
    parser.add_argument("--html_path", required=True, help="Path to original HTML file")
    parser.add_argument("--css_path", required=True, help="Path to original CSS file")
    parser.add_argument("--image", required=True, help="Path to instruction image file")
    parser.add_argument("--output", required=True, help="Path to output directory")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Bedrock model ID / inference profile")
    args = parser.parse_args()

    process_sample(args.html_path, args.css_path, args.image, args.output, args.model)


if __name__ == "__main__":
    main()