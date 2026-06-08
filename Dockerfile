# Use official Playwright image — Chromium + all deps already installed
# No need to run playwright install or install-deps manually
FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app code
COPY . .

# Create runtime directories
RUN mkdir -p data/sessions logs

ENV PYTHONUNBUFFERED=1

# Railway injects PORT automatically
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
