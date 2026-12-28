FROM python:3.12-slim

# =====================================================
# PYTHON & MEMORY CONFIGURATION
# =====================================================

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV MALLOC_ARENA_MAX=2

# Limit CPU thread usage.
ENV OMP_NUM_THREADS=1
ENV MKL_NUM_THREADS=1
ENV OPENBLAS_NUM_THREADS=1
ENV NUMEXPR_NUM_THREADS=1

WORKDIR /app

# =====================================================
# SYSTEM DEPENDENCIES
# =====================================================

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

# =====================================================
# PYTHON DEPENDENCIES (NO PYTORCH / TRANSFORMERS)
# =====================================================

COPY requirements-deploy.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements-deploy.txt

# =====================================================
# APPLICATION & ONNX MODEL FILES
# =====================================================

COPY backend ./backend
COPY frontend ./frontend

# Copy onnx-e5 directory from build context (contains sentencepiece.bpe.model).
# On GitHub/Render, onnx-e5/*.onnx is gitignored (174 MB > GitHub 100 MB limit),
# so pass ONNX_MODEL_URL (direct download URL, e.g. GitHub Release or S3).
ARG ONNX_MODEL_URL=""
COPY onnx-e5/ ./onnx-e5/

RUN ONNX_MODEL_URL="$ONNX_MODEL_URL" python -c "import os, sys, urllib.request; target = 'onnx-e5/model_int8emb.onnx'; spm = 'onnx-e5/sentencepiece.bpe.model'; url = os.environ.get('ONNX_MODEL_URL', '').strip(); assert os.path.exists(spm), 'Missing required tokenizer: ' + spm; (None if os.path.exists(target) else (print('ERROR: model_int8emb.onnx missing and ONNX_MODEL_URL is empty', file=sys.stderr) or sys.exit(1) if not url else (print('Downloading model_int8emb.onnx...') or urllib.request.urlretrieve(url, target)))); size = os.path.getsize(target); print(f'Model ready: {target} ({size / 1048576:.2f} MB)'); assert size > 50 * 1024 * 1024, f'Model too small: {size} bytes'" \
    && rm -f onnx-e5/model.onnx onnx-e5/tokenizer.json

# =====================================================
# SERVER CONFIGURATION
# =====================================================

ENV PORT=10000

EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '10000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4)"

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
