import time
import uuid
import logging
from typing import Literal
from pathlib import Path

from pydantic import BaseModel

from fastapi import (
    APIRouter,
    Depends,
    File,
    UploadFile,
    HTTPException
)

from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db

from backend.models import (
    UserProfile,
    Document,
    DocumentChunk,
    DocumentSummary,
    ProcessingHistory
)

from backend.services.storage_service import (
    upload_file,
    delete_file,
    generate_download_url
)

from backend.services.document_processor import extract_document_text

from backend.services.ai_service import (
    summarize_text,
    categorize_document
)

from backend.services.embedding_service import generate_embeddings


# =====================================================
# ROUTER CONFIGURATION
# =====================================================

router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg"
}

ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream"
    },
    ".txt": {"text/plain", "text/csv", "application/octet-stream"},
    ".png": {"image/png", "application/octet-stream"},
    ".jpg": {"image/jpeg", "image/jpg", "application/octet-stream"},
    ".jpeg": {"image/jpeg", "image/jpg", "application/octet-stream"},
}


def ensure_user_profile(db: Session, user_id: str):
    """Ensure the authenticated user exists in user_profiles."""
    profile = (
        db.query(UserProfile)
        .filter(UserProfile.auth_user_id == user_id)
        .first()
    )
    if not profile:
        profile = UserProfile(auth_user_id=user_id)
        db.add(profile)
        db.flush()
    return profile


# =====================================================
# SEMANTIC CHUNK CONFIGURATION
# =====================================================

CHUNK_SIZE = 200
CHUNK_OVERLAP = 40


# =====================================================
# DATABASE ERROR HANDLING
# =====================================================

def safe_rollback(db: Session):
    try:
        db.rollback()

    except Exception:
        logger.exception("Database rollback failed.")

        try:
            db.close()
        except Exception:
            logger.exception("Database session close failed.")


# =====================================================
# TEXT CHUNKING
# =====================================================

def split_page_into_chunks(page_text: str):

    words = page_text.split()

    if not words:
        return []

    chunks = []

    step = CHUNK_SIZE - CHUNK_OVERLAP

    for start in range(0, len(words), step):

        chunk_words = words[start:start + CHUNK_SIZE]

        if not chunk_words:
            break

        chunks.append(" ".join(chunk_words))

        if start + CHUNK_SIZE >= len(words):
            break

    return chunks


# =====================================================
# DOCUMENT TEXT RECONSTRUCTION
# =====================================================

def reconstruct_document_text(chunks):

    pages = {}
    previous_chunk = {}

    for chunk in chunks:

        page_number = chunk.page_number
        words = (chunk.content or "").split()

        if not words:
            continue

        if page_number not in pages:
            pages[page_number] = []
            previous_chunk[page_number] = None

        previous = previous_chunk[page_number]

        if previous:

            overlap = 0

            max_overlap = min(
                CHUNK_OVERLAP,
                len(words),
                len(previous)
            )

            for size in range(max_overlap, 0, -1):

                if previous[-size:] == words[:size]:
                    overlap = size
                    break

            words = words[overlap:]

        pages[page_number].extend(words)

        if words:
            previous_chunk[page_number] = words

    return "\n\n".join(
        " ".join(pages[page])
        for page in sorted(pages)
    )


# =====================================================
# SUMMARY REQUEST MODEL
# =====================================================

class SummaryRequest(BaseModel):

    source_language: Literal[
        "English",
        "Hindi",
        "Odia"
    ] = "English"

    language: Literal[
        "English",
        "Hindi",
        "Odia"
    ] = "English"

    style: Literal[
        "simple",
        "standard",
        "detailed"
    ] = "simple"


# =====================================================
# UPLOAD DOCUMENT
# =====================================================

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    filename = Path(
        file.filename or "document"
    ).name

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:

        raise HTTPException(
            status_code=400,
            detail="Unsupported file type."
        )

    content_type = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    allowed_mimes = ALLOWED_MIME_TYPES.get(extension, set())

    if content_type not in allowed_mimes:

        raise HTTPException(
            status_code=400,
            detail=f"Invalid MIME type ({content_type}) for {extension} file."
        )

    storage_key = None
    upload_started = time.perf_counter()
    try:

        # -------------------------------------------------
        # 1. READ FILE WITH SIZE PROTECTION
        # -------------------------------------------------

        file_content = await file.read(MAX_FILE_SIZE + 1)

        if not file_content:

            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty."
            )

        if len(file_content) > MAX_FILE_SIZE:

            raise HTTPException(
                status_code=413,
                detail="File size exceeds the maximum allowed limit of 10 MB."
            )

        logger.info(
            "Starting document upload: %s (%s bytes)",
            filename,
            len(file_content)
        )

        # -------------------------------------------------
        # 2. EXTRACT DOCUMENT TEXT
        # -------------------------------------------------

        logger.info("Upload stage 1: Extracting document text.")

        extracted_pages = extract_document_text(
            file_content,
            filename
        )

        if not extracted_pages:

            raise HTTPException(
                status_code=400,
                detail="No readable content found in the document."
            )

        full_text = "\n\n".join(
            page.get("text", "")
            for page in extracted_pages
            if page.get("text", "").strip()
        )

        if not full_text.strip():

            raise HTTPException(
                status_code=400,
                detail="No readable text found in the uploaded document."
            )

        logger.info(
            "Text extraction completed. Pages: %s",
            len(extracted_pages)
        )

        # -------------------------------------------------
        # 3. GENERATE INITIAL SUMMARY AND CATEGORY
        # -------------------------------------------------

        logger.info("Upload stage 2: Generating summary.")

        summary = summarize_text(
            full_text,
            language="English",
            source_language="English",
            style="simple"
        )

        category = categorize_document(full_text)

        if not summary or not summary.strip():
            raise ValueError("Initial summary generation returned empty text.")

        # -------------------------------------------------
        # 4. UPLOAD ORIGINAL FILE TO STORAGE
        # -------------------------------------------------

        logger.info("Upload stage 3: Uploading original file.")

        storage_key = (
            f"{current_user['user_id']}/"
            f"{uuid.uuid4()}_{filename}"
        )

        upload_file(
            file_content,
            storage_key,
            content_type
        )

        file_size_bytes = len(file_content)
        # Release uploaded file bytes before chunking/embedding.
        del file_content

        # -------------------------------------------------
        # 5. CREATE DOCUMENT RECORD
        # -------------------------------------------------

        logger.info("Upload stage 4: Creating document record.")

        ensure_user_profile(db, current_user["user_id"])

        document = Document(
            owner_auth_id=current_user["user_id"],
            original_filename=filename,
            storage_key=storage_key,
            content_type=content_type,
            file_size=file_size_bytes,
            page_count=len(extracted_pages),
            status="processing",
            category=category
        )

        db.add(document)
        db.flush()

        
        # -------------------------------------------------
        # 6. CREATE DOCUMENT CHUNKS AND PROCESS IN BATCHES
        # -------------------------------------------------

        logger.info(
            "Upload stage 5: Creating document chunks in small batches."
        )

        EMBEDDING_BATCH_SIZE = 2

        pending_chunks = []

        chunk_index = 0
        total_chunks = 0
        embedded_chunks = 0

        def save_embedding_batch(batch_chunks):

            nonlocal embedded_chunks

            if not batch_chunks:
                return

            # Save chunk records and generate their database IDs.
            db.flush()

            batch_texts = [
                chunk.content
                for chunk in batch_chunks
            ]

            # Generate embeddings only for this small batch.
            embeddings = generate_embeddings(batch_texts)

            if len(embeddings) != len(batch_chunks):
                raise ValueError(
                    "Embedding count does not match document chunk count."
                )

            embedding_records = []

            for chunk, embedding in zip(batch_chunks, embeddings):

                if len(embedding) != 384:
                    raise ValueError(
                        "Invalid embedding dimension. Expected 384."
                    )

                vector_string = (
                    "["
                    + ",".join(str(value) for value in embedding)
                    + "]"
                )

                embedding_records.append({
                    "document_id": str(document.id),
                    "chunk_id": str(chunk.id),
                    "embedding": vector_string
                })

            # Insert only the current batch.
            db.execute(
                text("""
                    INSERT INTO document_embeddings (
                        document_id,
                        chunk_id,
                        embedding
                    )
                    VALUES (
                        :document_id,
                        :chunk_id,
                        CAST(:embedding AS vector)
                    )
                """),
                embedding_records
            )

            embedded_chunks += len(batch_chunks)

            logger.info(
                "Saved embedding batch. Progress: %s chunks.",
                embedded_chunks
            )

            # Release temporary batch references.
            del batch_texts
            del embeddings
            del embedding_records

        # -------------------------------------------------
        # 7. CREATE CHUNKS AND GENERATE EMBEDDINGS
        # -------------------------------------------------

        for page_index, page in enumerate(extracted_pages):

            page_text = page.get("text", "").strip()

            if not page_text:
                continue

            page_number = page.get(
                "page_number",
                page_index + 1
            )

            page_chunks = split_page_into_chunks(page_text)

            for chunk_content in page_chunks:

                chunk = DocumentChunk(
                    document_id=document.id,
                    chunk_index=chunk_index,
                    page_number=page_number,
                    content=chunk_content
                )

                db.add(chunk)

                pending_chunks.append(chunk)

                chunk_index += 1
                total_chunks += 1

                # Process each batch immediately.
                if len(pending_chunks) >= EMBEDDING_BATCH_SIZE:

                    save_embedding_batch(pending_chunks)

                    pending_chunks.clear()

        # Process the remaining chunks.
        if pending_chunks:

            save_embedding_batch(pending_chunks)

            pending_chunks.clear()

        logger.info(
            "Document chunk processing completed. "
            "Total chunks: %s | Embedded chunks: %s",
            total_chunks,
            embedded_chunks
        )

        if total_chunks != embedded_chunks:
            raise ValueError(
                "Not all document chunks received embeddings."
            )

        # -------------------------------------------------
        # 8. SAVE INITIAL SUMMARY & PROCESSING HISTORY
        # -------------------------------------------------

        db.add(
            DocumentSummary(
                document_id=document.id,
                summary_text=summary
            )
        )

        document.status = "processed"
        elapsed_ms = round((time.perf_counter() - upload_started) * 1000, 1)

        from datetime import datetime, timezone

        db.add(
            ProcessingHistory(
                document_id=document.id,
                task_type="upload_and_index",
                status="completed",
                details={
                    "pages": len(extracted_pages),
                    "total_chunks": total_chunks,
                    "embedded_chunks": embedded_chunks,
                    "category": category,
                    "duration_ms": elapsed_ms
                },
                completed_at=datetime.now(timezone.utc)
            )
        )

        # -------------------------------------------------
        # 9. COMMIT TRANSACTION
        # -------------------------------------------------

        logger.info("Upload stage 6: Committing database records.")

        db.commit()
        db.refresh(document)

        logger.info(
            "Document uploaded successfully: %s",
            filename
        )

        return {
            "message": "Document uploaded and processed successfully",
            "document": {
                "id": str(document.id),
                "filename": document.original_filename,
                "file_size": document.file_size,
                "page_count": document.page_count,
                "category": document.category,
                "status": document.status,
                "summary": summary,
                "total_chunks": total_chunks,
                "embedded_chunks": embedded_chunks
            }
        }

    except HTTPException:

        safe_rollback(db)
        raise

    except Exception as e:

        logger.exception(
            "DOCUMENT UPLOAD FAILED | Filename: %s | Error: %r",
            filename,
            e
        )

        safe_rollback(db)

        if storage_key:

            try:
                delete_file(storage_key)

            except Exception:

                logger.exception(
                    "Failed to clean up uploaded storage file."
                )

        raise HTTPException(
            status_code=500,
            detail="Document processing failed. Check backend logs."
        )

    finally:

        await file.close()


# =====================================================
# GET ALL DOCUMENTS
# =====================================================

@router.get("/")
def get_documents(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    rows = (
        db.query(Document, DocumentSummary.summary_text)
        .outerjoin(
            DocumentSummary,
            DocumentSummary.document_id == Document.id
        )
        .filter(
            Document.owner_auth_id == current_user["user_id"]
        )
        .order_by(Document.created_at.desc())
        .all()
    )

    results = [
        {
            "id": str(document.id),
            "filename": document.original_filename,
            "file_size": document.file_size,
            "content_type": document.content_type,
            "page_count": document.page_count,
            "category": document.category,
            "status": document.status,
            "summary": summary_text,
            "created_at": (
                document.created_at.isoformat()
                if document.created_at else None
            )
        }
        for document, summary_text in rows
    ]

    return {
        "message": "Documents retrieved successfully",
        "total_documents": len(results),
        "documents": results
    }


# =====================================================
# GENERATE DOCUMENT SUMMARY
# =====================================================

@router.post("/{document_id}/summary")
def generate_document_summary(
    document_id: uuid.UUID,
    request: SummaryRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    try:

        document = (
            db.query(Document)
            .filter(
                Document.id == document_id,
                Document.owner_auth_id == current_user["user_id"]
            )
            .first()
        )

        if not document:

            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        document_id_value = document.id
        filename = document.original_filename

        chunks = (
            db.query(DocumentChunk)
            .filter(
                DocumentChunk.document_id == document_id_value
            )
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )

        extracted_text = reconstruct_document_text(chunks).strip()

        if not extracted_text:

            raise HTTPException(
                status_code=400,
                detail="No extracted text is available for this document."
            )

        if (
            request.language != "English"
            or request.source_language != "English"
        ):

            raise HTTPException(
                status_code=400,
                detail="Currently, AI summarization supports English only."
            )

        summary = summarize_text(
            extracted_text,
            language="English",
            source_language="English",
            style=request.style
        )

        if not summary or not summary.strip():

            raise ValueError(
                "The summarization system returned an empty summary."
            )

        existing_summary = (
            db.query(DocumentSummary)
            .filter(
                DocumentSummary.document_id == document_id_value
            )
            .first()
        )

        if existing_summary:
            existing_summary.summary_text = summary

        else:
            db.add(
                DocumentSummary(
                    document_id=document_id_value,
                    summary_text=summary
                )
            )

        db.commit()

        return {
            "success": True,
            "message": "AI summary generated successfully",
            "document_id": str(document_id_value),
            "filename": filename,
            "summary": summary,
            "source_language": "English",
            "language": "English",
            "style": request.style,
            "generated": True
        }

    except HTTPException:
        safe_rollback(db)
        raise

    except ValueError as e:

        safe_rollback(db)

        logger.exception("Summary generation validation error.")

        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception:

        safe_rollback(db)

        logger.exception("AI summary generation failed.")

        raise HTTPException(
            status_code=500,
            detail="Unable to generate document summary. Please try again."
        )


# =====================================================
# DOWNLOAD DOCUMENT
# =====================================================

@router.get("/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    format: Literal["redirect", "json"] = "redirect",
    disposition: Literal["attachment", "inline"] = "attachment",
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    document = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.owner_auth_id == current_user["user_id"]
        )
        .first()
    )

    if not document:

        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if not document.storage_key:

        raise HTTPException(
            status_code=404,
            detail="Document file is not available in storage."
        )

    try:

        download_url = generate_download_url(
            document.storage_key,
            document.original_filename,
            disposition=disposition
        )

        if format == "json":
            return {
                "document_id": str(document.id),
                "filename": document.original_filename,
                "content_type": document.content_type,
                "download_url": download_url
            }

        return RedirectResponse(
            url=download_url,
            status_code=307
        )

    except Exception:

        logger.exception("Document download URL generation failed.")

        raise HTTPException(
            status_code=500,
            detail="Unable to generate document download link."
        )


# =====================================================
# DELETE DOCUMENT
# =====================================================

@router.delete("/{document_id}")
def delete_document(
    document_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    document = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.owner_auth_id == current_user["user_id"]
        )
        .first()
    )

    if not document:

        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    filename = document.original_filename
    storage_key = document.storage_key

    try:

        # Delete database records first, within one transaction.

        db.execute(
            text("""
                DELETE FROM document_embeddings
                WHERE document_id = :document_id
            """),
            {"document_id": str(document_id)}
        )

        db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document.id
        ).delete(synchronize_session=False)

        db.query(DocumentSummary).filter(
            DocumentSummary.document_id == document.id
        ).delete(synchronize_session=False)

        db.query(ProcessingHistory).filter(
            ProcessingHistory.document_id == document.id
        ).delete(synchronize_session=False)

        db.delete(document)

        db.commit()

        # Remove original storage file after database commit.

        if storage_key:

            try:
                delete_file(storage_key)

            except Exception:

                logger.exception(
                    "Database deletion succeeded but storage cleanup failed."
                )

        return {
            "message": "Document deleted successfully",
            "document_id": str(document_id),
            "filename": filename
        }

    except Exception:

        safe_rollback(db)

        logger.exception("Document deletion failed.")

        raise HTTPException(
            status_code=500,
            detail="Unable to delete document."
        )


# =====================================================
# GET SINGLE DOCUMENT DETAILS
# =====================================================

@router.get("/{document_id}")
def get_document(
    document_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    document = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.owner_auth_id == current_user["user_id"]
        )
        .first()
    )

    if not document:

        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    document_summary = (
        db.query(DocumentSummary)
        .filter(
            DocumentSummary.document_id == document.id
        )
        .first()
    )

    chunks = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == document.id
        )
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )

    extracted_text = reconstruct_document_text(chunks)

    return {
        "message": "Document details retrieved successfully",
        "document": {
            "id": str(document.id),
            "filename": document.original_filename,
            "file_size": document.file_size,
            "content_type": document.content_type,
            "page_count": document.page_count,
            "category": document.category,
            "status": document.status,
            "summary": (
                document_summary.summary_text
                if document_summary else None
            ),
            "extracted_text": extracted_text,
            "created_at": (
                document.created_at.isoformat()
                if document.created_at else None
            ),
            "updated_at": (
                document.updated_at.isoformat()
                if document.updated_at else None
            )
        }
    }
