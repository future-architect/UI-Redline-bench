import argparse
import io
import base64
import json
import logging
import sys
import time
from mimetypes import guess_type
from pathlib import Path
from PIL import Image
from typing import Optional, Tuple, Dict, Any

import httpx
from openai import OpenAI, APITimeoutError

from llm_utils import get_openai_client

# Logger setup
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Default Configuration
DEFAULT_MODEL = "gpt-5"

# Prompts
SYSTEM_PROMPT = "You are an AI assistant who support various software development tasks."
USER_PROMPT_TEMPLATE = (
    "You will be provided with the HTML and CSS code for a website, along with "
    "an image containing modification instructions for the website. "
    "Follow these instructions and output the modified HTML and CSS. "
    "The output must be in JSON format.\n\n"
    "```html\n{html_code}\n```\n"
    "```css\n{css_code}\n```\n\n"
)

# JSON Schema for Structured Output
WEBSITE_CODE_SCHEMA = {
    "name": "website_code",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "html": {
                "type": "object",
                "properties": {"file_name": {"type": "string"}, "code": {"type": "string"}},
                "required": ["file_name", "code"],
                "additionalProperties": False,
            },
            "css": {
                "type": "object",
                "properties": {"file_name": {"type": "string"}, "code": {"type": "string"}},
                "required": ["file_name", "code"],
                "additionalProperties": False,
            },
        },
        "required": ["html", "css"],
        "additionalProperties": False,
    },
}


def encode_image(image_input: str | Image.Image) -> str:
    if isinstance(image_input, Image.Image): # PIL Image Object
        buffered = io.BytesIO()
        # Web UI screenshots/redlines are best as PNG to avoid artifacts
        image_input.save(buffered, format="PNG")
        base64_encoded_data = base64.b64encode(buffered.getvalue()).decode('utf-8')
        mime_type = "image/png"
    else: # File Path
        path = Path(image_input)
        if not path.exists():
            raise FileNotFoundError(f"Image file not found: {image_input}")
        with open(path, "rb") as f:
            base64_encoded_data = base64.b64encode(f.read()).decode('utf-8')
        mime_type, _ = guess_type(image_input)
        if mime_type is None:
            mime_type = 'application/octet-stream'

    return f"data:{mime_type};base64,{base64_encoded_data}"


def save_output(data: Dict[str, Any], output_dir: Path):
    """Saves the generated HTML and CSS to the output directory."""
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


def call_llm_inference(
    client: OpenAI,
    model_name: str,
    system_message: str,
    user_message: list,
    json_schema: Dict[str, Any],
) -> Tuple[float, Optional[str]]:
    """
    Calls the OpenAI API (Azure or Standard) with retries.
    """
    messages = [
        {"role": "system", "content": system_message},
        {"role": "user", "content": user_message}
    ]

    # Prepare common arguments
    kwargs = {
        "model": model_name,
        "messages": messages,
        "reasoning_effort": "high",
        "response_format": {"type": "json_schema", "json_schema": json_schema},
        "temperature": 1.0,
        "seed": 42,
    }

    start_time = time.monotonic()
    
    for attempt in range(3):
        try:
            logger.info(f"Inference attempt {attempt + 1} with model {model_name}...")
            
            response = client.chat.completions.create(**kwargs)
            final_content = response.choices[0].message.content

            end_time = time.monotonic()
            latency = end_time - start_time
            return latency, final_content

        except (APITimeoutError, httpx.ReadTimeout) as e:
            logger.warning(f"Timeout error: {e}")
            if attempt == 2: break
        except Exception as e:
            logger.warning(f"Unexpected error: {e}")
            if attempt == 2: break
            time.sleep(1) # Wait a bit before retry

    return 0.0, None


def run_inference(
    client: OpenAI, 
    html_code: str, 
    css_code: str,
    image_path: str,
    output_dir: str,
    model_name: str = DEFAULT_MODEL,
):
    """Constructs prompt, runs inference, and saves result."""
    
    # Construct User Message
    text_prompt = USER_PROMPT_TEMPLATE.format(html_code=html_code, css_code=css_code)
    image_base64 = encode_image(image_path)
    
    user_message = [
        {"type": "text", "text": text_prompt},
        {"type": "image_url", "image_url": {"url": image_base64}}
    ]

    # Execute Inference
    latency, raw_response = call_llm_inference(
        client, 
        model_name,
        SYSTEM_PROMPT, 
        user_message, 
        WEBSITE_CODE_SCHEMA
    )

    if not raw_response:
        logger.error("Inference failed after retries.")
        sys.exit(1)

    logger.info(f"Inference completed in {latency:.2f}s")

    # Parse and Save
    try:
        parsed_data = json.loads(raw_response)
        save_output(parsed_data, Path(output_dir))
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON: {e}")
        
        # Save raw response for debugging
        error_path = Path(output_dir) / "error_response.txt"
        error_path.parent.mkdir(parents=True, exist_ok=True)
        with open(error_path, "w", encoding="utf-8") as f:
            f.write(raw_response)


def process_sample(html_path: str, css_path: str, image_path: str, output_dir: str,
                   model_name: str = DEFAULT_MODEL) -> None:
    client = get_openai_client()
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
    parser = argparse.ArgumentParser(description="Run GPT inference (Azure or Standard) to generate UI code.")
    parser.add_argument("--html_path", required=True, help="Path to original HTML file")
    parser.add_argument("--css_path", required=True, help="Path to original CSS file")
    parser.add_argument("--image", required=True, help="Path to instruction image file")
    parser.add_argument("--output", required=True, help="Path to output directory")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help="Model (or Azure deployment) name (e.g., gpt-5, gpt-5.4)")
    args = parser.parse_args()

    process_sample(args.html_path, args.css_path, args.image, args.output, args.model)


if __name__ == "__main__":
    main()