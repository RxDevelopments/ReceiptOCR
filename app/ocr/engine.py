import asyncio
import logging
from app.config import settings
from app.utils.concurrency import ConcurrencyManager
from app.ocr.local_ocr import run_local_ocr_sync
from app.ocr.parser import parse_receipt_text, is_valid_result
from app.ocr.cloud_ocr import run_cloud_ocr_sync

logger = logging.getLogger("app.ocr.engine")

# Initialize global ConcurrencyManager
local_ocr_concurrency = ConcurrencyManager(
    max_concurrent=settings.max_concurrent_local_ocr,
    max_queue=settings.max_local_ocr_queue
)

class ResourceLimitError(Exception):
    pass

async def process_receipt(image_bytes: bytes) -> dict:
    """
    Process the uploaded receipt image bytes:
    1. Check if the local execution + queue limit is reached.
       - If reached, immediately fallback to cloud.
    2. Acquire a semaphore to limit concurrent PaddleOCR processes.
    3. Run OpenCV + PaddleOCR in a thread pool with a timeout.
    4. Pass OCR raw text lines to regex parser.
    5. Check if parsed result is complete (has amount and date).
       - If incomplete, timeout, or errors, fallback to Gemini cloud API.
    """
    # 1. Concurrency limit check
    if not await local_ocr_concurrency.enter_pipeline():
        logger.warning("Local OCR load capacity exceeded. Direct fallback to Cloud OCR.")
        return await execute_cloud_route(image_bytes, "Local OCR queue limit exceeded")

    try:
        # 2. Local execution under concurrency control
        logger.info("Starting local OCR pipeline...")
        async with local_ocr_concurrency.semaphore:
            try:
                # Execute CPU-bound OCR in a background thread to prevent blocking event loop
                raw_text = await asyncio.wait_for(
                    asyncio.to_thread(run_local_ocr_sync, image_bytes),
                    timeout=settings.local_timeout_seconds
                )
            except asyncio.TimeoutError as te:
                logger.warning(f"Local OCR timed out after {settings.local_timeout_seconds} seconds.")
                raise RuntimeError("Local OCR timeout") from te

        # 3. Text Parsing
        structured_data = parse_receipt_text(raw_text)

        # 4. Result validation
        if not is_valid_result(structured_data):
            logger.warning("Local parsing result is insufficient. Fallback required.")
            raise ValueError("Insufficient local parse results")

        logger.info("Local OCR processing and parsing succeeded.")
        return {
            "status": "success",
            "processed_by": "local",
            "data": structured_data
        }

    except Exception as e:
        logger.warning(f"Falling back to Cloud API due to local route issue: {str(e)}")
        return await execute_cloud_route(image_bytes, str(e))

    finally:
        # 5. Exit pipeline and release slots
        await local_ocr_concurrency.exit_pipeline()

async def execute_cloud_route(image_bytes: bytes, reason: str) -> dict:
    """Execute the fallback route to Gemini API."""
    try:
        # Run cloud API call in a thread
        cloud_data = await asyncio.to_thread(
            run_cloud_ocr_sync,
            image_bytes,
            settings.gemini_api_key,
            settings.gemini_model
        )
        return {
            "status": "success",
            "processed_by": "cloud",
            "data": cloud_data
        }
    except Exception as cloud_err:
        logger.critical(
            f"Double failure: Local failed ({reason}) and Cloud OCR also failed ({str(cloud_err)})."
        )
        return {
            "status": "error",
            "processed_by": "none",
            "reason": f"OCR failed. Local error: {reason}. Cloud error: {str(cloud_err)}"
        }
