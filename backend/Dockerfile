FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/app/data/boloform.db \
    PDF_OUTPUT_DIR=/app/data/pdfs

WORKDIR /app

# Install Telugu, Devanagari, regional Indian, and Latin fonts for ReportLab Unicode PDFs
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-lohit-telu \
    fonts-lohit-deva \
    fonts-lohit-deva-marathi \
    fonts-lohit-taml \
    fonts-lohit-knda \
    fonts-lohit-mlym \
    fonts-lohit-beng-bengali \
    fonts-lohit-beng-assamese \
    fonts-lohit-gujr \
    fonts-lohit-guru \
    fonts-lohit-orya \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY tests ./tests
COPY pytest.ini .

RUN mkdir -p /app/data/pdfs

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
