import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from app.main import app
from app.ocr.engine import local_ocr_concurrency
from tests.generate_mock_receipt import generate_receipt_image

client = TestClient(app)

@pytest.fixture(autouse=True)
def reset_concurrency():
    """Reset the concurrency manager state before each test."""
    local_ocr_concurrency.active_and_waiting = 0

def test_health_check():
    """Verify that the health check endpoint works."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}

def test_file_validation():
    """Verify size limits and format checks."""
    # Test invalid MIME type
    response = client.post(
        "/api/v1/ocr",
        files={"file": ("test.txt", b"some text content", "text/plain")}
    )
    assert response.status_code == 400
    assert "MIME type" in response.json()["detail"] or "format" in response.json()["detail"]

    # Test file size limit (10MB + 1 byte)
    large_payload = b"0" * (10 * 1024 * 1024 + 1)
    response = client.post(
        "/api/v1/ocr",
        files={"file": ("test.jpg", large_payload, "image/jpeg")}
    )
    assert response.status_code == 413
    assert "large" in response.json()["detail"].lower()

@patch("app.ocr.engine.run_local_ocr_sync")
def test_successful_local_ocr(mock_local_ocr):
    """Test successful OCR and parsing via the local route."""
    # Mock local OCR to return lines that the regex parser will understand
    mock_local_ocr.return_value = [
        "*** RECEIPT ***",
        "SHIBUYA SUPERMARKET",
        "DATE: 2026-07-15 12:34:56",
        "TOTAL: 1,280"
    ]
    
    mock_image = generate_receipt_image("SHIBUYA SUPERMARKET", 1280, "2026-07-15 12:34:56")
    
    response = client.post(
        "/api/v1/ocr",
        files={"file": ("receipt.png", mock_image, "image/png")}
    )
    
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["status"] == "success"
    assert json_data["processed_by"] == "local"
    assert json_data["data"]["store_name"] == "SHIBUYA SUPERMARKET"
    assert json_data["data"]["total_amount"] == 1280
    assert json_data["data"]["transaction_date"] == "2026-07-15T12:34:56"

@patch("app.ocr.engine.run_local_ocr_sync")
@patch("app.ocr.engine.run_cloud_ocr_sync")
def test_fallback_on_incomplete_local_parse(mock_cloud_ocr, mock_local_ocr):
    """Test automatic fallback to cloud when local parsing fails/is incomplete."""
    # Local OCR returns lines with no date and total amount
    mock_local_ocr.return_value = [
        "*** RECEIPT ***",
        "SHIBUYA SUPERMARKET"
    ]
    
    # Cloud OCR succeeds
    mock_cloud_ocr.return_value = {
        "store_name": "SHIBUYA SUPERMARKET",
        "total_amount": 1280,
        "transaction_date": "2026-07-15T12:34:56"
    }

    mock_image = generate_receipt_image("SHIBUYA SUPERMARKET", 1280, "2026-07-15 12:34:56")
    
    response = client.post(
        "/api/v1/ocr",
        files={"file": ("receipt.png", mock_image, "image/png")}
    )
    
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["status"] == "success"
    assert json_data["processed_by"] == "cloud"
    assert json_data["data"]["store_name"] == "SHIBUYA SUPERMARKET"
    assert json_data["data"]["total_amount"] == 1280
    assert json_data["data"]["transaction_date"] == "2026-07-15T12:34:56"
    mock_cloud_ocr.assert_called_once()

@patch("app.ocr.engine.run_local_ocr_sync")
@patch("app.ocr.engine.run_cloud_ocr_sync")
def test_concurrency_capacity_direct_fallback(mock_cloud_ocr, mock_local_ocr):
    """Test that requests automatically skip local OCR and call cloud if queue capacity is exceeded."""
    # Artificially set capacity usage to max (concurrency limit + queue limit)
    local_ocr_concurrency.active_and_waiting = (
        local_ocr_concurrency.max_concurrent + local_ocr_concurrency.max_queue
    )
    
    # Mock cloud OCR response
    mock_cloud_ocr.return_value = {
        "store_name": "CLOUD STORE",
        "total_amount": 9990,
        "transaction_date": "2026-07-15T00:00:00"
    }
    
    mock_image = generate_receipt_image("CLOUD STORE", 9990, "2026-07-15 00:00:00")
    
    response = client.post(
        "/api/v1/ocr",
        files={"file": ("receipt.png", mock_image, "image/png")}
    )
    
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["status"] == "success"
    assert json_data["processed_by"] == "cloud"
    assert json_data["data"]["store_name"] == "CLOUD STORE"
    # Local OCR must not have been called because we exceeded capacity
    mock_local_ocr.assert_not_called()
    mock_cloud_ocr.assert_called_once()
