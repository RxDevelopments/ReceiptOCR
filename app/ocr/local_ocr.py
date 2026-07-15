import os
# Disable oneDNN/MKLDNN to prevent "ConvertPirAttribute2RuntimeAttribute not support" error on CPU
os.environ["FLAGS_use_mkldnn"] = "0"
os.environ["PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT"] = "0"

import cv2
import numpy as np
import logging
from paddleocr import PaddleOCR

logger = logging.getLogger("app.ocr.local")

# Global reference to PaddleOCR instance
ocr_model = None

def init_ocr():
    global ocr_model
    if ocr_model is None:
        logger.info("Initializing PaddleOCR model (lang='japan', use_textline_orientation=True, enable_mkldnn=False)...")
        # Initialize PaddleOCR on CPU
        ocr_model = PaddleOCR(lang="japan", use_textline_orientation=True, enable_mkldnn=False)
        logger.info("PaddleOCR model initialized successfully.")
    return ocr_model

def preprocess_image(image_bytes: bytes) -> np.ndarray:
    """
    Preprocess image using OpenCV:
    - Decode image from bytes.
    - Convert to grayscale.
    - Apply CLAHE for contrast enhancement.
    - Resize if dimensions are too large to speed up CPU OCR.
    """
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image bytes into OpenCV format.")

    # Convert to grayscale
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Apply CLAHE to improve contrast (especially under poor lighting)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    # Resize if too large to limit CPU load while preserving OCR readability
    max_dim = 1500
    h, w = enhanced.shape
    if max(h, w) > max_dim:
        scale = max_dim / max(h, w)
        new_w = int(w * scale)
        new_h = int(h * scale)
        enhanced = cv2.resize(enhanced, (new_w, new_h), interpolation=cv2.INTER_AREA)
        logger.info(f"Resized image from {w}x{h} to {new_w}x{new_h} for OCR.")

    # Convert back to 3-channel BGR as PaddleOCR 3.x preprocessors expect shape[2] to be present (3 channels)
    bgr_enhanced = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)
    return bgr_enhanced

def run_local_ocr_sync(image_bytes: bytes) -> list[str]:
    """
    Synchronous local OCR pipeline:
    1. Preprocess image with OpenCV.
    2. Run PaddleOCR.
    3. Extract text lines (supports both PaddleOCR 2.x and 3.x result formats).
    """
    processed_img = preprocess_image(image_bytes)
    ocr = init_ocr()
    
    # Run OCR (no cls=True needed since use_textline_orientation is configured in constructor)
    results = ocr.ocr(processed_img)
    
    lines = []
    if results:
        for res in results:
            if isinstance(res, dict) and 'rec_texts' in res:
                # PaddleOCR 3.x dictionary response format
                lines.extend(res['rec_texts'])
            elif isinstance(res, list):
                # PaddleOCR 2.x list of list response format: [ [ [ [x, y], ... ], (text, confidence) ], ... ]
                for line in res:
                    if isinstance(line, list) and len(line) > 1 and isinstance(line[1], tuple):
                        lines.append(line[1][0])
                    elif isinstance(line, str):
                        lines.append(line)
            
    logger.info(f"Local OCR complete. Extracted {len(lines)} lines of text.")
    return lines

