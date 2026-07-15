# Hybrid Receipt OCR API Specification

This document defines the API specification for integration with the Hybrid Receipt OCR API. Clients can use this endpoint to upload receipt images (JPEG/PNG) and receive structured JSON containing the store name, total amount, and transaction date.

---

## 1. Endpoint Overview

*   **URL:** `/api/v1/ocr`
*   **Method:** `POST`
*   **Content-Type:** `multipart/form-data`
*   **Security:** None (or as configured in reverse proxy / API gateway)
*   **Health Check:** `GET /health` returns `{"status": "healthy"}`

---

## 2. Request Parameters

The request body must be sent as `multipart/form-data`.

| Field Name | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `file` | Binary (File) | Yes | Receipt image file. Must be JPEG or PNG. Max size: **10MB (10,485,760 bytes)**. |

---

## 3. Response Schema

### 3.1 Success Response (`200 OK`)

The response is a JSON object indicating the parsing result. The process can be routed to either `local` (local CPU-based OCR) or `cloud` (Gemini API fallback) depending on load and success.

#### Schema Fields:
*   **`status`** (string): Always `"success"`.
*   **`processed_by`** (string): Either `"local"` (processed by local PaddleOCR) or `"cloud"` (processed by Gemini API).
*   **`data`** (object):
    *   **`store_name`** (string or `null`): Extracted store name.
    *   **`total_amount`** (integer or `null`): Extracted purchase total (numeric only, clean of currency marks/commas).
    *   **`transaction_date`** (string or `null`): Transaction date in ISO 8601 format (`YYYY-MM-DDTHH:MM:SS`).

#### Example Response:
```json
{
  "status": "success",
  "processed_by": "local",
  "data": {
    "store_name": "TEST STORE",
    "total_amount": 1280,
    "transaction_date": "2026-07-15T12:34:56"
  }
}
```

---

### 3.2 Error Responses

#### A. File Format/Validation Error (`400 Bad Request`)
Returned when an invalid file type is uploaded (e.g. PDF, text file).
```json
{
  "detail": "Invalid file format. Only JPEG and PNG images are supported."
}
```

#### B. File Too Large (`413 Payload Too Large`)
Returned when the uploaded file exceeds the 10MB limit.
```json
{
  "detail": "File is too large. Maximum allowed size is 10MB."
}
```

#### C. Server/Double Route Failure (`500 Internal Server Error`)
Returned when local OCR fails/is overloaded AND the Gemini Cloud API fallback also encounters an error (e.g., rate limits, invalid API keys).
```json
{
  "status": "error",
  "processed_by": "none",
  "reason": "OCR failed. Local error: [Error details]. Cloud error: [Error details]"
}
```

---

## 4. Client Code Examples

Below are examples of how to integrate with the endpoint in different programming languages.

### 4.1 Python (using `requests`)

```python
import requests

def upload_receipt(image_path: str, server_url: str = "http://localhost:8000"):
    url = f"{server_url}/api/v1/ocr"
    
    # Identify mime-type
    mime_type = "image/png" if image_path.endswith(".png") else "image/jpeg"
    
    with open(image_path, "rb") as f:
        files = {
            "file": (image_path.split("/")[-1], f, mime_type)
        }
        
        try:
            response = requests.post(url, files=files)
            response.raise_for_status()
            result = response.json()
            
            print(f"Status: {result['status']}")
            print(f"Processed By: {result['processed_by']}")
            print(f"Data: {result['data']}")
            return result
        except requests.exceptions.HTTPError as err:
            print(f"HTTP Error: {err.response.status_code} - {err.response.text}")
        except Exception as e:
            print(f"Request failed: {str(e)}")

# Usage
# upload_receipt("receipt.jpg")
```

### 4.2 JavaScript (Fetch API - Browser / Node.js)

```javascript
async function uploadReceipt(fileInput, serverUrl = "http://localhost:8000") {
  const url = `${serverUrl}/api/v1/ocr`;
  
  // Create FormData object
  const formData = new FormData();
  // Assume fileInput is an HTML5 File object (e.g., from <input type="file">)
  formData.append("file", fileInput);

  try {
    const response = await fetch(url, {
      method: "POST",
      body: formData
    });

    if (!response.ok) {
      const errText = await response.text();
      throw new Error(`HTTP Error ${response.status}: ${errText}`);
    }

    const result = await response.json();
    console.log("Extraction Success:", result);
    return result;
  } catch (error) {
    console.error("Failed to upload receipt:", error.message);
  }
}
```

### 4.3 curl (Command Line)

```bash
curl -X POST \
  -F "file=@/path/to/receipt.jpg;type=image/jpeg" \
  http://localhost:8000/api/v1/ocr
```
