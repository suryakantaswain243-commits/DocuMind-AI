# DocuMind AI

### AI-Powered Smart Document Management System

DocuMind AI is a lightweight, production-focused SaaS platform that helps authenticated users upload, extract, summarize, semantically search, and chat with their private documents.

## Key Features

- **Authentication & Privacy:** Neon Auth (EdDSA JWT verification) with strict per-user ownership isolation on every endpoint.
- **Document Upload & Processing:** Supports PDF, DOCX, TXT, PNG, JPG, and JPEG up to 10 MB with extension + MIME validation, transactional DB/storage rollback, and `ProcessingHistory` tracking.
- **OCR & Extraction:** PyMuPDF page-by-page extraction, smart Tesseract OCR fallback (`eng`, `hin`, `ori`) for scanned pages and images, and LibreOffice DOCX-to-PDF conversion.
- **AI Document Summarizer:** Pure-Python English extractive summarization using TF-IDF, TextRank, and redundancy-aware selection (`simple`, `standard`, `detailed`). No external LLM required.
- **Hybrid Semantic Search:** `intfloat/multilingual-e5-small` (384-dim, ONNX Runtime CPU inference) combined with keyword matching via Reciprocal Rank Fusion (RRF), supporting both global and document-specific search.
- **AI Document Assistant (RAG):** Retrieves relevant document chunks using hybrid semantic/keyword search and answers questions with Groq (`openai/gpt-oss-20b`) including page citations and conversation history.
- **Object Storage:** Neon S3-compatible storage using `boto3` with presigned download URLs.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic, Uvicorn |
| Frontend | HTML5, CSS3, JavaScript (Inter font, responsive SaaS UI) |
| Database | Neon PostgreSQL + `pgvector` (HNSW cosine index) |
| Authentication | Neon Auth, JWT (`EdDSA` via `PyJWT` + `cryptography`) |
| Object Storage | Neon S3-compatible storage (`boto3`, `botocore`) |
| Embeddings | `intfloat/multilingual-e5-small` via ONNX Runtime (`model_int8emb.onnx`) + SentencePiece |
| AI Assistant | Groq API (`GROQ_MODEL=openai/gpt-oss-20b`) |
| Summarization | Extractive TF-IDF / TextRank (local pure Python) |
| Processing | PyMuPDF, PyTesseract, Pillow, LibreOffice |

## Memory Optimization (Render 512 MB Free Tier)

Running unquantized FP32 `model.onnx` with Hugging Face `tokenizer.json` consumes **~875 MB RSS**. Production DocuMind AI reduces this to **~332 MB** (and **~371 MB** with PDF/summary/S3/Groq loaded) using:

1. **SentencePiece tokenizer directly** (`onnx-e5/sentencepiece.bpe.model`): saves **~215 MB RAM** with exact XLM-RoBERTa token-ID parity.
2. **Per-row INT8 embedding compression** (`onnx-e5/model_int8emb.onnx`): compresses only the 366 MB `word_embeddings.weight` table while keeping all 12 transformer layers in FP32 — **174.26 MB** on disk, **0.999998** cosine similarity vs FP32, and **25/25** exact Top-5 ranking parity against stored Neon vectors.
3. **Lazy imports & singletons:** Defers `onnxruntime`, `sentencepiece`, `numpy`, `pymupdf`, `PIL`, `pytesseract`, `boto3`, and `groq` until first use (`~79.6 MB` idle startup RSS).
4. **Constrained runtime:** Single Uvicorn worker (`--workers 1`), 1-thread sequential ONNX Runtime with `enable_cpu_mem_arena=False` / `enable_mem_pattern=False`, `BATCH_SIZE=2`, `MAX_SEQUENCE_LENGTH=256`, `MALLOC_ARENA_MAX=2`, and serialized LibreOffice/OCR execution.

## Project Structure

```text
DocuMind-AI/
├── backend/
│   ├── main.py
│   ├── auth.py
│   ├── database.py
│   ├── models/
│   │   └── __init__.py
│   ├── routes/
│   │   ├── chat.py
│   │   ├── documents.py
│   │   └── search.py
│   └── services/
│       ├── ai_service.py
│       ├── document_processor.py
│       ├── embedding_service.py
│       └── storage_service.py
├── frontend/
│   ├── css/
│   ├── js/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   └── dashboard.html
├── onnx-e5/
│   ├── model_int8emb.onnx
│   └── sentencepiece.bpe.model
├── Dockerfile
├── .dockerignore
├── requirements-deploy.txt
├── requirements.txt
└── README.md
```

## Environment Variables

Configure these in `.env` (never commit secrets):

- `DATABASE_URL`
- `NEON_AUTH_BASE_URL`
- `NEON_AUTH_JWKS_URL`
- `AWS_STORAGE_BUCKET`
- `AWS_ENDPOINT_URL_S3`
- `AWS_REGION`
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `GROQ_API_KEY`
- `GROQ_MODEL` (default: `openai/gpt-oss-20b`)

## Local Run

```powershell
.\venv\Scripts\Activate.ps1
pip install -r requirements-deploy.txt
uvicorn backend.main:app --reload
```

Open `http://localhost:8000` in your browser.

## Docker Deployment (Render)

```bash
docker build -t documind-ai .
docker run -p 10000:10000 --env-file .env documind-ai
```

> **Note:** `onnx-e5/model_int8emb.onnx` (174 MB) exceeds GitHub's 100 MB standard push limit. Host it via Git LFS or a GitHub Release downloaded during the Docker build stage before deploying to Render.

## Developer

**Suryakanta Swain**
B.Tech — Computer Science and Engineering (AI & ML)
GITA Autonomous College, Bhubaneswar, Odisha
