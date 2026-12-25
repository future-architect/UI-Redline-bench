import argparse
import io
import json
import logging
import sys
import time
from pathlib import Path
from PIL import Image
from typing import Optional, Tuple, Dict, Any, List

from google import genai
from google.genai import types

from llm_utils import get_gemini_client

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-2.5-pro"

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
    "type": "object",
    "properties": {
        "html": {
            "type": "object",
            "properties": {"file_name": {"type": "string"}, "code": {"type": "string"}},
            "required": ["file_name", "code"],
        },
        "css": {
            "type": "object",
            "properties": {"file_name": {"type": "string"}, "code": {"type": "string"}},
            "required": ["file_name", "code"],
        },
    },
    "required": ["html", "css"],
}


def load_image_part(image_input: str | Image.Image) -> types.Part:
    """Loads a local image file or PIL Image and converts it to a Gemini Part object."""
    if isinstance(image_input, Image.Image):
        buffered = io.BytesIO()
        image_input.save(buffered, format="PNG")
        image_bytes = buffered.getvalue()
    else:
        path = Path(image_input)
        if not path.exists():
            raise FileNotFoundError(f"Image file not found: {image_input}")
        with open(path, 'rb') as f:
            image_bytes = f.read()
    
    return types.Part.from_bytes(
        data=image_bytes,
        mime_type="image/png"
    )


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


def call_gemini_inference(
    client: genai.Client,
    model_name: str,
    system_message: str,
    contents: List[Any],
    json_schema: Dict[str, Any]
) -> Tuple[float, Optional[str]]:
    """
    Calls the Gemini API (synchronous) with retries.
    Maintains the exact inference configuration provided.
    """
    
    # Exact configuration from user request
    config = types.GenerateContentConfig(
        system_instruction=system_message,
        response_mime_type="application/json",
        response_schema=json_schema,
        temperature=1,
        seed=42,
        # Preserving specific thinking budget
        thinking_config=types.ThinkingConfig(thinking_budget=16000)
    )

    start_time = time.monotonic()
    
    for attempt in range(3):
        try:
            logger.info(f"Inference attempt {attempt + 1} with model {model_name}...")
            
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config
            )
            
            # Parse response parts to separate thought and text
            final_text = ""
            thought_text = ""
            
            # Check if candidates exist
            if response.candidates and response.candidates[0].content.parts:
                for part in response.candidates[0].content.parts:
                    if part.thought:
                        # Thinking process
                        thought_text += part.text
                    else:
                        # Actual JSON answer
                        final_text += part.text
            
            if thought_text:
                logger.info(f"Thinking process captured ({len(thought_text)} chars).")

            end_time = time.monotonic()
            latency = end_time - start_time
            return latency, final_text

        except Exception as e:
            logger.warning(f"Gemini API Error: {e}")
            if attempt == 2: break
            time.sleep(2)

    return 0.0, None


def run_inference(
    client: genai.Client, 
    html_code: str, 
    css_code: str,
    image_path: str,
    output_dir: str,
    model_name: str = DEFAULT_MODEL,
):
    # 1. Prepare Inputs
    image_part = load_image_part(image_path)
    
    # Construct User Message exactly as in original code
    # contents = [text_prompt, image]
    text_prompt = USER_PROMPT_TEMPLATE.format(html_code=html_code, css_code=css_code)
    contents = [text_prompt, image_part]

    # 2. Execute Inference
    latency, raw_response = call_gemini_inference(
        client, 
        model_name, 
        SYSTEM_PROMPT, 
        contents, 
        WEBSITE_CODE_SCHEMA
    )

    if not raw_response:
        logger.error("Inference failed after retries.")
        sys.exit(1)

    logger.info(f"Inference completed in {latency:.2f}s")

    # 3. Parse and Save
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
    client = get_gemini_client()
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
    parser = argparse.ArgumentParser(description="Run Gemini inference to generate UI code.")
    parser.add_argument("--html_path", required=True, help="Path to original HTML file")
    parser.add_argument("--css_path", required=True, help="Path to original CSS file")
    parser.add_argument("--image", required=True, help="Path to instruction image file")
    parser.add_argument("--output", required=True, help="Path to output directory")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help="Gemini model name (e.g., gemini-2.5-pro, gemini-3.1-pro-preview)")
    args = parser.parse_args()

    process_sample(args.html_path, args.css_path, args.image, args.output, args.model)
    

if __name__ == "__main__":
    main()