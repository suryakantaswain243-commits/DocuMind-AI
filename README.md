# DocuMind AI

### AI-Powered Document Intelligence Platform

DocuMind AI is an intelligent document management and analysis platform that helps users upload, organize, search, summarize, and interact with their documents using Artificial Intelligence.

It combines document processing, semantic search, extractive text summarization, and a Retrieval-Augmented Generation (RAG) based AI assistant in one workspace.

## Key Features

- **User Authentication:** Secure registration and login.
- **Document Upload:** Upload PDF, DOCX, TXT, PNG, JPG, and JPEG files.
- **Document Management:** View, open, download, and delete uploaded documents.
- **AI Summarization:** Generate English summaries with Simple, Standard, and Detailed options.
- **Semantic Search:** Find relevant document content using vector embeddings.
- **AI Document Assistant:** Ask questions and receive context-aware answers.
- **Document Processing:** Extract and process text from supported documents.
- **File Validation:** Enforce supported formats and a 20 MB per-file upload limit.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| Database | Neon PostgreSQL |
| Authentication | Neon Auth, JWT |
| Embedding Model | multilingual-e5-small |
| AI Assistant | FLAN-T5-Small |
| Document Processing | Python document-processing libraries |
| Version Control | Git, GitHub |

## AI Components

### 1. AI Summarization
Uses an English-only extractive summarization pipeline incorporating TF-IDF, TextRank, and sentence-selection techniques.

### 2. Semantic Search
Uses `intfloat/multilingual-e5-small` to generate 384-dimensional embeddings for semantic document retrieval.

### 3. AI Document Assistant
Uses a Retrieval-Augmented Generation (RAG) workflow to retrieve relevant document content and generate answers with FLAN-T5-Small.

## Project Architecture

```text
DocuMind-AI/
│
├── backend/
│   ├── main.py
│   ├── auth.py
│   ├── database.py
│   ├── models.py
│   │
│   ├── routes/
│   │   ├── chat.py
│   │   ├── documents.py
│   │   └── search.py
│   │
│   └── services/
│       ├── ai_service.py
│       ├── document_processor.py
│       ├── embedding_service.py
│       └── storage_service.py
│
├── frontend/
│   ├── css/
│   ├── js/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   └── dashboard.html
│
├── requirements.txt
├── .gitignore
└── README.md
```

## Installation and Setup

### Prerequisites

- Python 3.11 or compatible version
- Git
- VS Code
- Neon PostgreSQL account

### 1. Clone the Repository

```bash
git clone https://github.com/suryakantaswain243-commits/DocuMind-AI.git
cd DocuMind-AI
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root and configure the database connection, authentication, and other required settings using the variable names expected by the backend.

Never publish your `.env` file or expose credentials.

### 5. Start the Backend

```bash
uvicorn backend.main:app --reload
```

### 6. Open the Frontend

Open `frontend/index.html` using a local development server and access the application.

## Project Objectives

- Simplify document management.
- Reduce the effort required to understand lengthy documents.
- Improve information retrieval through semantic search.
- Enable users to interact with their documents through AI.
- Integrate multiple AI capabilities into one platform.

## Future Enhancements

- Improved document summarization quality.
- More advanced document analytics.
- Enhanced retrieval accuracy.
- Additional document formats.
- Cloud deployment and scalability improvements.

## Developer

**Suryakanta Swain**

B.Tech – Computer Science and Engineering (AI & ML)

GITA Autonomous College, Bhubaneswar, Odisha

## Repository

[DocuMind AI – GitHub](https://github.com/suryakantaswain243-commits/DocuMind-AI)

---

*DocuMind AI — Making documents intelligent, searchable, and interactive.*
