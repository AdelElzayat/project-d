FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY ./cv_worker/requirements.txt ./cv_worker/requirements.txt
COPY ./cvcore ./cvcore
COPY ./contracts ./contracts
COPY ./cv_worker ./cv_worker
RUN pip install --no-cache-dir -r cv_worker/requirements.txt

RUN python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"

EXPOSE 8765 8766

CMD ["python", "-u", "cv_worker/worker.py"]
