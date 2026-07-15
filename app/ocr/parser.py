import re
import logging
from datetime import datetime

logger = logging.getLogger("app.ocr.parser")

def clean_number(text: str) -> int | None:
    """Extract digits and convert to integer."""
    # Remove commas, yen symbols, spaces, and other non-digit chars
    cleaned = re.sub(r'[^\d]', '', text)
    if cleaned:
        try:
            return int(cleaned)
        except ValueError:
            return None
    return None

def extract_store_name(lines: list[str]) -> str | None:
    """
    Extract the store name from the first few lines of the receipt text.
    Filters out lines containing phone numbers, dates, addresses, zip codes, and common headers.
    """
    # Patterns to exclude
    phone_pattern = re.compile(r'tel|電話|\d{2,4}-\d{2,4}-\d{4}', re.IGNORECASE)
    date_pattern = re.compile(r'\d{4}[-/年]|\d{2}[-/]\d{2}[-/]\d{2}')
    zip_pattern = re.compile(r'〒|\d{3}-\d{4}')
    address_pattern = re.compile(r'住所|県|市|区|町|村|ビル|階|F|丁目')
    receipt_header_pattern = re.compile(r'領収書|領収証|レシート|お買上明細|receipt|明細|^[=*#-]+$', re.IGNORECASE)

    # Search top 5 lines
    for line in lines[:5]:
        line_stripped = line.strip()
        if not line_stripped:
            continue
        
        # Skip lines matching exclusions
        if (phone_pattern.search(line_stripped) or 
            date_pattern.search(line_stripped) or 
            zip_pattern.search(line_stripped) or 
            address_pattern.search(line_stripped) or 
            receipt_header_pattern.search(line_stripped)):
            continue
        
        # Skip very short lines or lines that are just numbers/symbols
        if len(line_stripped) < 2 or re.match(r'^[0-9\W]+$', line_stripped):
            continue
            
        # The first matching line is assumed to be the store name
        return line_stripped
        
    return None

def extract_total_amount(lines: list[str]) -> int | None:
    """
    Extract the total purchase amount.
    Looks for keywords indicating the final paid total and parses the number.
    """
    total_keywords = ["合計", "現計", "お支払", "領収金額", "税込額", "合計金額", "御支払", "total", "paid"]
    exclude_keywords = ["ポイント", "値引", "割引", "小計", "税抜", "対象", "クーポン", "マイル"]

    # First pass: look for a line containing a total keyword and numeric values
    for line in lines:
        line_stripped = line.strip()
        # Skip if contains excluded words
        if any(ex in line_stripped for ex in exclude_keywords):
            continue
            
        if any(kw.lower() in line_stripped.lower() for kw in total_keywords):
            # Find numbers (with optional commas) in this line
            numbers = re.findall(r'[\d,，]+', line_stripped)
            if numbers:
                # Get the last number in the line (often the amount on the right side)
                val = clean_number(numbers[-1])
                if val is not None and val > 0:
                    return val

    # Second pass: if keyword is on one line and the amount is on the next line
    for i, line in enumerate(lines[:-1]):
        line_stripped = line.strip()
        if any(ex in line_stripped for ex in exclude_keywords):
            continue
        if any(kw.lower() in line_stripped.lower() for kw in total_keywords):
            next_line = lines[i+1].strip()
            numbers = re.findall(r'[\d,，]+', next_line)
            if numbers:
                val = clean_number(numbers[0])
                if val is not None and val > 0:
                    return val

    return None

def extract_transaction_date(lines: list[str]) -> str | None:
    """
    Extract the transaction date and time, formatting as ISO 8601 (YYYY-MM-DDTHH:MM:SS).
    """
    # 4-digit year pattern (e.g. 2026/07/15, 2026-7-15, 2026年07月15日)
    date_4y_pattern = re.compile(r'(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})')
    # 2-digit year pattern (e.g. 26/07/15, 26-07-15)
    date_2y_pattern = re.compile(r'(?<!\d)(\d{2})[-/](\d{1,2})[-/](\d{1,2})')
    # Time pattern (e.g. 12:34:56, 12:34, 12時34分)
    time_pattern = re.compile(r'(\d{1,2})[:：時](\d{2})(?:[:：分](\d{2}))?')

    extracted_date = None
    extracted_time = None

    for line in lines:
        line_stripped = line.strip()
        
        # 1. Look for Date
        if not extracted_date:
            m4 = date_4y_pattern.search(line_stripped)
            if m4:
                year, month, day = m4.groups()
                extracted_date = f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
            else:
                m2 = date_2y_pattern.search(line_stripped)
                if m2:
                    year, month, day = m2.groups()
                    # Assume 20xx for 2-digit years
                    extracted_date = f"20{int(year):02d}-{int(month):02d}-{int(day):02d}"

        # 2. Look for Time (often in the same line or nearby)
        mt = time_pattern.search(line_stripped)
        if mt:
            hour, minute, second = mt.groups()
            sec_val = int(second) if second else 0
            # Only set time if we haven't found one yet, or if this time is in the same line as the date
            if not extracted_time or (extracted_date and date_4y_pattern.search(line_stripped)):
                extracted_time = f"{int(hour):02d}:{int(minute):02d}:{sec_val:02d}"

    if extracted_date:
        time_str = extracted_time if extracted_time else "00:00:00"
        return f"{extracted_date}T{time_str}"

    return None

def parse_receipt_text(lines: list[str]) -> dict:
    """Parse store name, total amount, and transaction date from receipt text lines."""
    store_name = extract_store_name(lines)
    total_amount = extract_total_amount(lines)
    transaction_date = extract_transaction_date(lines)

    result = {
        "store_name": store_name,
        "total_amount": total_amount,
        "transaction_date": transaction_date
    }
    logger.info(f"Parsed results: {result}")
    return result

def is_valid_result(structured_data: dict) -> bool:
    """
    Validates if the parsed receipt data is complete.
    For local parsing to be considered successful, total_amount and transaction_date are required.
    """
    return (
        structured_data.get("total_amount") is not None and
        structured_data.get("transaction_date") is not None
    )
