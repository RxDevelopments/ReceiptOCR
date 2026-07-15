# Use Python 3.11 slim image
FROM python:3.11-slim

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system dependencies required for OpenCV, PaddlePaddle and PaddleOCR
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    python3-dev \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Upgrade pip and install wheel
RUN pip install --no-cache-dir --upgrade pip wheel

# Copy requirements file
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Disable oneDNN/MKLDNN globally inside the container to prevent PirAttribute errors on CPU
ENV FLAGS_use_mkldnn=0
ENV PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT=0

# Pre-download PaddleOCR models to make the container ready and speed up the first request
RUN python -c "from paddleocr import PaddleOCR; PaddleOCR(lang='japan', use_textline_orientation=True, enable_mkldnn=False)"

# Copy application code and tests
COPY app/ ./app/
COPY tests/ ./tests/

# Expose port
EXPOSE 8000

# Run FastAPI app with uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
