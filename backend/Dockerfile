FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      libgl1 \
      libglib2.0-0 \
      curl \
  && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt

# Install CPU torch first so the later resolver doesn't pull the CUDA wheel.
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.4.1 \
 && pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app

RUN mkdir -p /app/data/pdfs

EXPOSE 8100

HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=5 \
  CMD curl -sf http://localhost:8100/api/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100"]
