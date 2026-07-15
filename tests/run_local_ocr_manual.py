import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.dirname(os.path.dirname(__file__))))

from app.ocr.local_ocr import run_local_ocr_sync
from app.ocr.parser import parse_receipt_text

def test_inference():
    image_path = "tests/mock_receipt.png"
    if not os.path.exists(image_path):
        print(f"Error: {image_path} does not exist.")
        return
        
    print(f"Reading image {image_path}...")
    with open(image_path, "rb") as f:
        image_bytes = f.read()
        
    print("Running local OCR inference...")
    try:
        lines = run_local_ocr_sync(image_bytes)
        print("\n=== Extracted lines ===")
        for i, line in enumerate(lines):
            print(f"{i}: {line}")
            
        print("\n=== Parsed Result ===")
        result = parse_receipt_text(lines)
        print(result)
        
    except Exception as e:
        import traceback
        print(f"Error occurred during inference: {str(e)}")
        traceback.print_exc()

if __name__ == "__main__":
    test_inference()
