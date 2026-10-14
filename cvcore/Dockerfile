FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# CRITICAL: System dependencies for OpenCV (even headless needs some libs)
# and for video codec support (ffmpeg for cv2.VideoCapture with RTSP/files)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies (layer caching)
COPY ./cvcore/requirements.txt ./cvcore/requirements.txt
COPY ./contracts ./contracts
RUN pip install --no-cache-dir -r cvcore/requirements.txt

# Copy application code
COPY ./cvcore ./cvcore
COPY ./contracts ./contracts

EXPOSE 8001

# Run the streaming FastAPI server
CMD ["tail", "-f", "/dev/null"]
