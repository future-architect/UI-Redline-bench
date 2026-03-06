import os
import boto3
from botocore.config import Config
from google import genai
from google.genai import types
from openai import OpenAI, AzureOpenAI

def get_openai_client() -> OpenAI:
    """Initializes OpenAI or AzureOpenAI client based on env vars."""
    api_key = os.environ.get("OPENAI_API_KEY")
    azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
    api_version = os.environ.get("OPENAI_API_VERSION")

    if not api_key:
        raise ValueError("Environment variable OPENAI_API_KEY is not set.")

    if azure_endpoint:
        return AzureOpenAI(
            api_key=api_key,
            api_version=api_version,
            azure_endpoint=azure_endpoint,
            timeout=1200
        )
    else:
        return OpenAI(api_key=api_key, timeout=1200)
    
def get_bedrock_client(region_name: str = None):
    """Initializes AWS Bedrock client."""
    region = region_name or os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1")
    config = Config(read_timeout=1200, retries={'max_attempts': 3, 'mode': 'standard'})
    return boto3.client(service_name='bedrock-runtime', region_name=region, config=config)

def get_gemini_client() -> genai.Client:
    """Initializes Google GenAI client."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Environment variable GEMINI_API_KEY is not set.")
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=1200*1000))

