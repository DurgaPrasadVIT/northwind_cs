FROM python:3.12-slim

WORKDIR /app

# System deps for pdfplumber (image handling) are pure-python here; keep image slim.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code. Policies + submissions are mounted/copied at the repo root in compose.
COPY app ./app
COPY scripts ./scripts

# Writable data dir (db, uploads, index). Mount a volume here for persistence.
ENV DATA_DIR=/data
VOLUME ["/data"]

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
