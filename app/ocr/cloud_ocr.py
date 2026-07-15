import io
import logging
from PIL import Image
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

logger = logging.getLogger("app.ocr.cloud")

class ReceiptData(BaseModel):
    store_name: str | None = Field(
        default=None, 
        description="店舗名。不明な場合や読み取れない場合はnullを設定してください。"
    )
    total_amount: int | None = Field(
        default=None, 
        description="合計金額。数値のみ。カンマや円記号などは除外し、不明な場合はnullを設定してください。"
    )
    transaction_date: str | None = Field(
        default=None, 
        description="購入日時、または発行日時。ISO 8601形式（YYYY-MM-DDTHH:MM:SS）で取得してください。時間が不明な場合は「YYYY-MM-DDT00:00:00」としてください。日時自体が不明な場合はnullを設定してください。"
    )

def run_cloud_ocr_sync(image_bytes: bytes, api_key: str, model_name: str) -> dict:
    """
    Call Google Gemini API using google-genai SDK to perform multimodal receipt extraction.
    Ensures structured JSON output matching ReceiptData schema.
    """
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not configured. Cloud fallback is unavailable.")

    logger.info(f"Initiating Gemini cloud OCR using model: {model_name}...")

    # Initialize Google GenAI client
    client = genai.Client(api_key=api_key)

    # Open image using PIL
    image = Image.open(io.BytesIO(image_bytes))

    prompt = (
        "Extract receipt information. Identify: \n"
        "1. Store name (store_name)\n"
        "2. Total receipt amount (total_amount) as number\n"
        "3. Date and time of purchase (transaction_date) as ISO 8601 string.\n"
        "If a field is missing, unclear, or can't be resolved, return null for it."
    )

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=[prompt, image],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ReceiptData,
            )
        )

        data = response.parsed
        if not data:
            raise RuntimeError("Cloud API returned empty parsed response.")

        result = {
            "store_name": data.store_name,
            "total_amount": data.total_amount,
            "transaction_date": data.transaction_date
        }
        logger.info(f"Cloud OCR succeeded: {result}")
        return result

    except Exception as e:
        logger.error(f"Failed to call Gemini API: {str(e)}")
        raise
