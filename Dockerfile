# =====================================================
# STAGE 1: BUILD OR FETCH COMPRESSED ONNX MODEL
# =====================================================
FROM python:3.12-slim AS model-builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir numpy onnx

COPY scripts/build_onnx_model.py ./scripts/build_onnx_model.py
COPY onnx-e5/ ./onnx-e5/

# Optional: set ONNX_MODEL_URL to download a pre-built model_int8emb.onnx.
# If unset, scripts/build_onnx_model.py automatically downloads the official
# intfloat/multilingual-e5-small ONNX model from Hugging Face and compresses
# its word_embeddings table to INT8 (~174 MB, exact ranking parity).
ARG ONNX_MODEL_URL=""
RUN ONNX_MODEL_URL="$ONNX_MODEL_URL" python scripts/build_onnx_model.py


# =====================================================
# STAGE 2: LEAN PRODUCTION RUNTIME IMAGE
# =====================================================
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV MALLOC_ARENA_MAX=2

# Limit CPU thread usage.
ENV OMP_NUM_THREADS=1
ENV MKL_NUM_THREADS=1
ENV OPENBLAS_NUM_THREADS=1
ENV NUMEXPR_NUM_THREADS=1

WORKDIR /app

# System dependencies for DOCX conversion and OCR.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    libreoffice-writer \
    libreoffice-core \
    fonts-liberation \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-hin \
    tesseract-ocr-ori \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Python runtime dependencies (NO PyTorch / Transformers / onnx build tools).
COPY requirements-deploy.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements-deploy.txt

# Application code & model artifacts.
COPY backend ./backend
COPY frontend ./frontend
COPY --from=model-builder /build/onnx-e5/model_int8emb.onnx ./onnx-e5/model_int8emb.onnx
COPY onnx-e5/sentencepiece.bpe.model ./onnx-e5/sentencepiece.bpe.model

ENV PORT=10000

EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '10000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4)"

CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --timeout-keep-alive 30 --limit-concurrency 20"]
