import io
import os
from PIL import Image, ImageDraw, ImageFont

def generate_receipt_image(store_name: str, total_amount: int, date_str: str) -> bytes:
    """
    Generate a mock receipt PNG image with text using PIL.
    Falls back to default font if Japanese-compatible fonts are not available.
    """
    width = 400
    height = 500
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    
    # Try to find a Japanese/ASCII font on the system
    font = None
    font_paths = [
        # Windows fonts
        "C:\\Windows\\Fonts\\msgothic.ttc",
        "C:\\Windows\\Fonts\\msmincho.ttc",
        "C:\\Windows\\Fonts\\arial.ttf",
        # Linux fonts
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/ipafont-gothic/ipag.ttf",
    ]
    
    for path in font_paths:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, 16)
                break
            except Exception:
                continue

    if font is None:
        font = ImageFont.load_default()

    # Use ASCII/English keywords alongside Japanese to ensure parser compatibility 
    # even when default font is used (where Japanese rendering may fail).
    lines = [
        "*** RECEIPT (領収書) ***",
        store_name,
        "Address: Tokyo, Shibuya 1-2-3",
        "TEL: 03-1234-5678",
        "-" * 45,
        f"DATE (日時): {date_str}",
        "RegNo: 001  TX: 8899",
        "-" * 45,
        "Item A           500",
        "Item B           600",
        "Tax (10%)        180",
        "-" * 45,
        f"TOTAL (合計): {total_amount:,}",
        f"PAID (現計): {total_amount:,}",
        "CHANGE (お釣): 0",
        "-" * 45,
        "THANK YOU!",
    ]
    
    y = 20
    for line in lines:
        draw.text((30, y), line, fill="black", font=font)
        y += 25
        
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()

if __name__ == "__main__":
    # If run directly, save a mock receipt for manual review
    img_data = generate_receipt_image("TEST STORE", 1280, "2026-07-15 12:34:56")
    os.makedirs("tests", exist_ok=True)
    with open("tests/mock_receipt.png", "wb") as f:
        f.write(img_data)
    print("Generated tests/mock_receipt.png")
