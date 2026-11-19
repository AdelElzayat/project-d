FROM python:3.13-slim AS base

# Prevent Python from writing .pyc files and enable unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install system dependencies (for psycopg binary, cryptography)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libpq-dev \
        gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (layer caching)
COPY ./backend/requirements.txt ./backend/requirements.txt
COPY ./contracts ./contracts
RUN cd /app/backend && pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY ./backend ./backend
COPY ./contracts ./contracts

EXPOSE 8000

# Run FastAPI via Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
