FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY web ./web
EXPOSE 8000
# DOCUFUSION_API must be supplied by the host environment / secret store.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
