import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, UploadFile, HTTPException, status
from fastapi.responses import JSONResponse
from app.ocr.local_ocr import init_ocr
from app.ocr.engine import process_receipt

# Configure logging format and levels
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("app.main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan event handler to warm up/initialize PaddleOCR model on startup."""
    logger.info("Application starting up...")
    try:
        # Pre-initialize local OCR model to avoid latency on the first request
        init_ocr()
    except Exception as e:
        logger.error(f"Failed to pre-initialize PaddleOCR during startup: {str(e)}")
        logger.warning("Application will start but local OCR might fail or have startup overhead.")
    yield
    logger.info("Application shutting down...")

app = FastAPI(
    title="Hybrid Receipt OCR API",
    description="Processes receipt images using local CPU OCR (PaddleOCR) with Google Gemini cloud fallback.",
    version="1.0.0",
    lifespan=lifespan
)

# Max file size limit: 10MB
MAX_FILE_SIZE = 10 * 1024 * 1024

@app.get("/health")
def health_check():
    """Simple health check endpoint."""
    return {"status": "healthy"}

@app.post("/api/v1/ocr")
async def ocr_receipt(file: UploadFile = File(...)):
    """
    OCR receipt endpoint.
    Accepts multipart/form-data file upload (JPEG/PNG, max 10MB).
    Returns parsed structured receipt data.
    """
    # 1. Validate file content type
    if file.content_type not in ["image/jpeg", "image/png", "image/jpg"]:
        logger.warning(f"Rejected upload with invalid MIME type: {file.content_type}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file format. Only JPEG and PNG images are supported."
        )

    # 2. Validate file size (reads up to MAX_FILE_SIZE + 1 bytes)
    content = await file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        logger.warning("Rejected upload exceeding 10MB size limit.")
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File is too large. Maximum allowed size is 10MB."
        )

    # 3. Process the receipt using the hybrid engine
    logger.info(f"Processing receipt: {file.filename} ({len(content)} bytes)")
    response = await process_receipt(content)

    # 4. Handle double route failure
    if response.get("status") == "error":
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=response
        )

    return response
