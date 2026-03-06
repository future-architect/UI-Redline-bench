import argparse
import io
import json
import time
import openai
import httpx
from openai import OpenAI
from pathlib import Path
import base64
from mimetypes import guess_type
from PIL import Image

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="local",
    timeout=1200
)

def get_response(model_name, system_message, user_message, json_schema=None):
    messages = [
        {"role": "system", "content": system_message},
        {"role": "user", "content": user_message}
    ]
    start_time = time.monotonic()
    for _ in range(3):
        output = ""
        try:
            resp = client.chat.completions.create(model=model_name, messages=messages, 
                                                response_format={"type": "json_schema", "json_schema": json_schema},
                                                extra_body={"chat_template_kwargs": {"enable_thinking": True}},
                                                temperature=1.0, seed=42, max_tokens=30000)
            break
        except (openai.APITimeoutError, httpx.ReadTimeout) as e:
            print(f"Stop due to error: {e}", flush=True)
            break 
        except Exception as e:  
            print(f"Retrying due to error: {e}", flush=True) 
            pass
    else:
        print("error", flush=True)
        return False

    end_time = time.monotonic()
    latency = end_time - start_time
    chat_response = resp.choices[0].message.content
    return latency, resp, chat_response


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


def modify_base_on_image(html_code, css_code, image_path, output_dir):
    image_base64_url = encode_image(image_path)
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    json_schema = {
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
    model_name = "Qwen/Qwen3-VL-32B-Thinking"
    system_message = "You are an AI assistant who support various software development tasks."
    user_message = [  
            { 
                "type": "text", 
                "text": "You will be provided with the HTML and CSS code for a website, along with an image containing modification instructions for the website. Follow these instructions and output the modified HTML and CSS. The output must be in JSON format.\n\n```html\n{html_code}\n```\n```css\n{css_code}\n```\n\n" 
            },
            { 
                "type": "image_url",
                "image_url": {
                    "url": image_base64_url
                }
            }
        ]
    user_message[0]["text"] = user_message[0]["text"].format(html_code=html_code, css_code=css_code)
    latency, resp, chat_response = get_response(model_name, system_message, user_message, json_schema)
    try:
        think_response, json_response = chat_response.split("</think>")
        json_response = json_response.strip()
        chat_response = json.loads(json_response)
    except Exception as e:
        print(f"error: {e}", flush=True) 
        print(f"chat_response: {chat_response}", flush=True)
        with open(output_dir+"/error_response.txt", "w") as f:
            f.write(chat_response)
        return latency, False
    with open(output_dir+"/"+chat_response["html"]["file_name"], "w") as f:
        f.write(chat_response["html"]["code"]+"\n")
    with open(output_dir+"/"+chat_response["css"]["file_name"], "w") as f:
        f.write(chat_response["css"]["code"]+"\n")

def process_sample(html_path, css_path, image_path, output_dir):
    with open(html_path) as f:
        html_code = f.read()
    with open(css_path) as f:
        css_code = f.read()
    return modify_base_on_image(html_code, css_code, image_path, output_dir)

if __name__=="__main__":
    parser = argparse.ArgumentParser(description="Evaluate UI code generation using VLM.")
    parser.add_argument("--html_path", required=True, help="Path to original HTML file")
    parser.add_argument("--css_path", required=True, help="Path to original CSS file")
    parser.add_argument("--image", required=True, help="Path to instruction image file")
    parser.add_argument("--output", required=True, help="Path to output directory")
    args = parser.parse_args()

    process_sample(args.html_path, args.css_path, args.image, args.output)

