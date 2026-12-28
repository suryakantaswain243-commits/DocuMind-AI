
import logging
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import ChatConversation, ChatMessage
from backend.services.ai_service import generate_answer
from backend.services.embedding_service import generate_embedding


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/chat",
    tags=["Document Assistant"]
)

MAX_CONTEXT_CHARS = 18000
MAX_RETRIEVED_CHUNKS = 10
SMALL_DOC_CHUNK_THRESHOLD = 12


# =====================================================
# REQUEST MODELS
# =====================================================

class ConversationRequest(BaseModel):
    title: str | None = Field(
        default="New Chat",
        max_length=255
    )


class ChatRequest(BaseModel):
    question: str = Field(
        min_length=2,
        max_length=2000
    )
    document_id: uuid.UUID


# =====================================================
# RETRIEVE RELEVANT DOCUMENT CHUNKS (RAG)
# =====================================================

_CHAT_STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an", "and", "or", "of",
    "in", "on", "to", "for", "with", "by", "from", "what", "which",
    "who", "when", "where", "why", "how", "does", "do", "did", "can",
    "could", "would", "should", "this", "that", "these", "those", "it",
    "its", "about", "into", "tell", "me", "explain", "give", "please"
}


def _extract_chat_keywords(question: str) -> list[str]:
    words = re.findall(r"\w+", question.lower(), flags=re.UNICODE)
    seen = []
    for word in words:
        if word not in _CHAT_STOPWORDS and len(word) > 1 and word not in seen:
            seen.append(word)
    return seen[:8]


def _is_overview_question(question: str) -> bool:
    return bool(re.search(
        r"\b(overview|summary|summarize|summarise|main purpose|about|"
        r"abstract|introduction|objective|objectives|goal|goals|title)\b",
        question,
        flags=re.IGNORECASE
    ))


def _auto_title_from_question(question: str) -> str:
    clean = re.sub(r"\s+", " ", question).strip()
    if len(clean) <= 56:
        return clean
    return clean[:53].rsplit(" ", 1)[0] + "..."


def retrieve_document_chunks(
    db: Session,
    document_id: str,
    user_id: str,
    question: str,
    top_k: int = MAX_RETRIEVED_CHUNKS
):
    """
    Retrieve the most relevant chunks for a question from the selected
    document using hybrid semantic (E5 ONNX) + keyword RRF ranking.
    Small documents include all chunks in order for full context.
    """
    total_chunks = db.execute(
        text("""
            SELECT COUNT(*)
            FROM document_chunks dc
            INNER JOIN documents d ON d.id = dc.document_id
            WHERE d.id = CAST(:document_id AS uuid)
              AND d.owner_auth_id = :user_id
        """),
        {"document_id": document_id, "user_id": user_id}
    ).scalar() or 0

    if total_chunks == 0:
        return []

    if total_chunks <= SMALL_DOC_CHUNK_THRESHOLD:
        return db.execute(
            text("""
                SELECT
                    d.id AS document_id,
                    d.original_filename AS filename,
                    dc.id AS chunk_id,
                    dc.chunk_index AS chunk_index,
                    dc.content AS content,
                    dc.page_number AS page_number,
                    NULL::float AS similarity,
                    NULL::float AS relevance_score
                FROM document_chunks dc
                INNER JOIN documents d ON d.id = dc.document_id
                WHERE d.id = CAST(:document_id AS uuid)
                  AND d.owner_auth_id = :user_id
                ORDER BY dc.chunk_index ASC
            """),
            {"document_id": document_id, "user_id": user_id}
        ).mappings().all()

    try:
        query_embedding = generate_embedding(question)
        vector_string = "[" + ",".join(str(v) for v in query_embedding) + "]"

        keywords = _extract_chat_keywords(question)
        kw_params = {}
        if keywords:
            kw_conds = []
            kw_scores = []
            for idx, kw in enumerate(keywords):
                pname = f"kw_{idx}"
                if kw.isascii():
                    kw_conds.append(f"dc.content ~* :{pname}")
                    kw_scores.append(f"CASE WHEN dc.content ~* :{pname} THEN 1 ELSE 0 END")
                    kw_params[pname] = rf"\m{re.escape(kw)}\M"
                else:
                    kw_conds.append(f"dc.content ILIKE :{pname}")
                    kw_scores.append(f"CASE WHEN dc.content ILIKE :{pname} THEN 1 ELSE 0 END")
                    kw_params[pname] = f"%{kw}%"
            kw_where = " OR ".join(kw_conds)
            kw_score_expr = " + ".join(kw_scores)
        else:
            kw_where = "FALSE"
            kw_score_expr = "0"

        candidate_limit = min(max(top_k * 3, 24), 60)

        sql = text(f"""
            WITH vector_candidates AS (
                SELECT
                    de.chunk_id,
                    1 - (de.embedding <=> CAST(:embedding AS vector)) AS similarity,
                    ROW_NUMBER() OVER (
                        ORDER BY de.embedding <=> CAST(:embedding AS vector)
                    ) AS vector_rank
                FROM document_embeddings de
                INNER JOIN documents d ON d.id = de.document_id
                WHERE d.id = CAST(:document_id AS uuid)
                  AND d.owner_auth_id = :user_id
                ORDER BY de.embedding <=> CAST(:embedding AS vector)
                LIMIT :candidate_limit
            ),
            keyword_candidates AS (
                SELECT
                    dc.id AS chunk_id,
                    ({kw_score_expr}) AS keyword_score,
                    ROW_NUMBER() OVER (
                        ORDER BY ({kw_score_expr}) DESC, dc.chunk_index ASC
                    ) AS keyword_rank
                FROM document_chunks dc
                INNER JOIN documents d ON d.id = dc.document_id
                WHERE d.id = CAST(:document_id AS uuid)
                  AND d.owner_auth_id = :user_id
                  AND ({kw_where})
                LIMIT :candidate_limit
            ),
            combined AS (
                SELECT
                    COALESCE(v.chunk_id, k.chunk_id) AS chunk_id,
                    COALESCE(v.similarity, 0.0) AS similarity,
                    (
                        COALESCE(1.0 / (60 + v.vector_rank), 0.0)
                        + COALESCE(1.0 / (60 + k.keyword_rank), 0.0)
                    ) AS relevance_score
                FROM vector_candidates v
                FULL OUTER JOIN keyword_candidates k
                    ON v.chunk_id = k.chunk_id
            )
            SELECT
                d.id AS document_id,
                d.original_filename AS filename,
                dc.id AS chunk_id,
                dc.chunk_index AS chunk_index,
                dc.content AS content,
                dc.page_number AS page_number,
                c.similarity,
                c.relevance_score
            FROM combined c
            INNER JOIN document_chunks dc ON dc.id = c.chunk_id
            INNER JOIN documents d ON d.id = dc.document_id
            WHERE d.owner_auth_id = :user_id
            ORDER BY c.relevance_score DESC, c.similarity DESC
            LIMIT :top_k
        """)

        params = {
            "embedding": vector_string,
            "document_id": document_id,
            "user_id": user_id,
            "candidate_limit": candidate_limit,
            "top_k": top_k
        }
        params.update(kw_params)

        rows = list(db.execute(sql, params).mappings().all())
        if rows:
            # For overview/purpose questions on long docs, always ensure
            # the opening chunk (title/abstract) is included.
            if _is_overview_question(question) and all(r["chunk_index"] != 0 for r in rows):
                intro_chunk = db.execute(
                    text("""
                        SELECT
                            d.id AS document_id,
                            d.original_filename AS filename,
                            dc.id AS chunk_id,
                            dc.chunk_index AS chunk_index,
                            dc.content AS content,
                            dc.page_number AS page_number,
                            NULL::float AS similarity,
                            NULL::float AS relevance_score
                        FROM document_chunks dc
                        INNER JOIN documents d ON d.id = dc.document_id
                        WHERE d.id = CAST(:document_id AS uuid)
                          AND d.owner_auth_id = :user_id
                          AND dc.chunk_index = 0
                        LIMIT 1
                    """),
                    {"document_id": document_id, "user_id": user_id}
                ).mappings().first()
                if intro_chunk:
                    rows.append(intro_chunk)

            # Sort selected chunks into document reading order for coherence.
            return sorted(rows, key=lambda r: r["chunk_index"])

    except Exception:
        logger.exception("RAG retrieval failed; falling back to ordered chunks.")

    return db.execute(
        text("""
            SELECT
                d.id AS document_id,
                d.original_filename AS filename,
                dc.id AS chunk_id,
                dc.chunk_index AS chunk_index,
                dc.content AS content,
                dc.page_number AS page_number,
                NULL::float AS similarity,
                NULL::float AS relevance_score
            FROM document_chunks dc
            INNER JOIN documents d ON d.id = dc.document_id
            WHERE d.id = CAST(:document_id AS uuid)
              AND d.owner_auth_id = :user_id
            ORDER BY dc.chunk_index ASC
            LIMIT :top_k
        """),
        {"document_id": document_id, "user_id": user_id, "top_k": top_k}
    ).mappings().all()


# =====================================================
# BUILD DOCUMENT CONTEXT
# =====================================================

def build_document_context(results):
    """
    Build document context from retrieved chunks in document order.
    Preserve page references and relevance metadata for the frontend.
    """

    context_parts = []
    sources = []
    total_chars = 0

    for result in results:

        content = (result["content"] or "").strip()

        if not content:
            continue

        remaining = MAX_CONTEXT_CHARS - total_chars

        if remaining <= 0:
            break

        content = content[:remaining]

        source_number = len(sources) + 1
        page_number = result["page_number"]
        raw_sim = result.get("similarity")
        raw_rel = result.get("relevance_score")

        context_parts.append(
            f"[Source {source_number}]\n"
            f"Page: {page_number}\n"
            f"Content: {content}"
        )

        sources.append({
            "source_number": source_number,
            "document_id": str(result["document_id"]),
            "filename": result["filename"],
            "page_number": page_number,
            "chunk_id": str(result["chunk_id"]),
            "similarity": round(float(raw_sim), 4) if raw_sim is not None else None,
            "relevance_score": round(float(raw_rel), 6) if raw_rel is not None else None
        })

        total_chars += len(content)

        if total_chars >= MAX_CONTEXT_CHARS:
            break

    return "\n\n".join(context_parts), sources


# =====================================================
# CREATE CONVERSATION
# =====================================================

@router.post("/conversations")
def create_conversation(
    request: ConversationRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        conversation = ChatConversation(
            auth_user_id=current_user["user_id"],
            title=request.title or "New Chat"
        )

        db.add(conversation)
        db.commit()
        db.refresh(conversation)

        return {
            "message": "Conversation created successfully",
            "conversation_id": conversation.id,
            "title": conversation.title
        }

    except Exception:
        db.rollback()
        logger.exception("Conversation creation failed")

        raise HTTPException(
            status_code=500,
            detail="Could not create conversation."
        )


# =====================================================
# SEND MESSAGE USING GROQ
# =====================================================

@router.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    request: ChatRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        user_id = current_user["user_id"]
        question = request.question.strip()
        document_id_str = str(request.document_id)

        logger.info("=" * 60)
        logger.info("DOCUMIND AI DOCUMENT ASSISTANT")
        logger.info("QUESTION: %s", question)
        logger.info("DOCUMENT ID: %s", document_id_str)

        # ---------------------------------------------
        # VERIFY CONVERSATION OWNERSHIP
        # ---------------------------------------------

        conversation = db.query(ChatConversation).filter(
            ChatConversation.id == conversation_id,
            ChatConversation.auth_user_id == user_id
        ).first()

        if not conversation:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

        # ---------------------------------------------
        # VERIFY DOCUMENT OWNERSHIP
        # ---------------------------------------------

        document_check = db.execute(
            text("""
                SELECT id, original_filename
                FROM documents
                WHERE id = CAST(:document_id AS uuid)
                  AND owner_auth_id = :user_id
            """),
            {
                "document_id": document_id_str,
                "user_id": user_id
            }
        ).mappings().first()

        if not document_check:
            raise HTTPException(
                status_code=404,
                detail="Selected document was not found in your library."
            )

        logger.info(
            "SELECTED DOCUMENT: %s",
            document_check["original_filename"]
        )

        # ---------------------------------------------
        # LOAD CONVERSATION HISTORY
        # ---------------------------------------------

        history_messages = db.query(ChatMessage).filter(
            ChatMessage.conversation_id == conversation_id
        ).order_by(
            ChatMessage.created_at.desc(),
            ChatMessage.id.desc()
        ).limit(8).all()

        conversation_history = [
            {
                "role": message.role,
                "content": message.content
            }
            for message in reversed(history_messages)
            if message.role in ("user", "assistant")
        ]

        logger.info(
            "CONVERSATION HISTORY: %s messages",
            len(conversation_history)
        )

        # ---------------------------------------------
        # RETRIEVE RELEVANT DOCUMENT CHUNKS (RAG)
        # ---------------------------------------------

        document_chunks = retrieve_document_chunks(
            db=db,
            document_id=document_id_str,
            user_id=user_id,
            question=question
        )

        logger.info(
            "DOCUMENT CHUNKS RETRIEVED: %s",
            len(document_chunks)
        )

        # ---------------------------------------------
        # BUILD DOCUMENT CONTEXT
        # ---------------------------------------------

        context, sources = build_document_context(
            document_chunks
        )

        logger.info(
            "DOCUMENT CONTEXT LENGTH: %s characters",
            len(context)
        )

        logger.info(
            "SOURCE PAGES: %s",
            [source["page_number"] for source in sources]
        )

        # ---------------------------------------------
        # GENERATE ANSWER USING GROQ
        # ---------------------------------------------

        if not context.strip():

            answer = (
                "I couldn't find readable content in the "
                "selected document. Please check whether "
                "the document has been processed successfully."
            )

        else:

            answer = generate_answer(
                question=question,
                context=context,
                conversation_history=conversation_history
            )

            if not isinstance(answer, str) or not answer.strip():

                answer = (
                    "I found document content, but couldn't "
                    "generate an answer. Please try again."
                )

        logger.info(
            "GROQ ANSWER GENERATED: %s words",
            len(answer.split())
        )

        # ---------------------------------------------
        # SAVE CHAT MESSAGES
        # ---------------------------------------------

        db.add(
            ChatMessage(
                conversation_id=conversation_id,
                role="user",
                content=question
            )
        )

        db.add(
            ChatMessage(
                conversation_id=conversation_id,
                role="assistant",
                content=answer
            )
        )

        conversation.updated_at = datetime.now(timezone.utc)

        if not conversation.title or conversation.title.strip().lower() == "new chat":
            conversation.title = _auto_title_from_question(question)

        db.commit()

        logger.info("CHAT RESPONSE SAVED SUCCESSFULLY")
        logger.info("=" * 60)

        return {
            "message": "Answer generated successfully",
            "conversation_id": conversation_id,
            "document_id": document_id_str,
            "question": question,
            "answer": answer,
            "sources": sources
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:

        db.rollback()

        logger.exception("DOCUMENT ASSISTANT REQUEST FAILED")

        raise HTTPException(
            status_code=500,
            detail="Chat request failed. Check backend logs."
        )


# =====================================================
# LIST USER CONVERSATIONS
# =====================================================

@router.get("/conversations")
def list_conversations(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    conversations = db.query(ChatConversation).filter(
        ChatConversation.auth_user_id == current_user["user_id"]
    ).order_by(
        ChatConversation.updated_at.desc()
    ).all()

    return {
        "total_conversations": len(conversations),

        "conversations": [
            {
                "id": conversation.id,
                "title": conversation.title,
                "created_at": (
                    conversation.created_at.isoformat()
                    if conversation.created_at else None
                ),
                "updated_at": (
                    conversation.updated_at.isoformat()
                    if conversation.updated_at else None
                )
            }
            for conversation in conversations
        ]
    }


# =====================================================
# DELETE ONE CONVERSATION
# =====================================================

@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    try:

        conversation = db.query(ChatConversation).filter(
            ChatConversation.id == conversation_id,
            ChatConversation.auth_user_id == current_user["user_id"]
        ).first()

        if not conversation:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

        db.query(ChatMessage).filter(
            ChatMessage.conversation_id == conversation_id
        ).delete(synchronize_session=False)

        db.delete(conversation)
        db.commit()

        return {
            "message": "Conversation deleted successfully.",
            "conversation_id": conversation_id
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:

        db.rollback()

        logger.exception("Conversation deletion failed")

        raise HTTPException(
            status_code=500,
            detail="Could not delete conversation."
        )


# =====================================================
# DELETE ALL USER CONVERSATIONS
# =====================================================

@router.delete("/conversations")
def delete_all_conversations(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    try:

        user_conversations = db.query(ChatConversation).filter(
            ChatConversation.auth_user_id == current_user["user_id"]
        ).all()

        conversation_ids = [
            conversation.id
            for conversation in user_conversations
        ]

        if conversation_ids:

            db.query(ChatMessage).filter(
                ChatMessage.conversation_id.in_(conversation_ids)
            ).delete(synchronize_session=False)

            db.query(ChatConversation).filter(
                ChatConversation.auth_user_id == current_user["user_id"]
            ).delete(synchronize_session=False)

        db.commit()

        return {
            "message": "All conversations deleted successfully.",
            "deleted_conversations": len(conversation_ids)
        }

    except Exception:

        db.rollback()

        logger.exception("Deleting all conversations failed")

        raise HTTPException(
            status_code=500,
            detail="Could not delete conversations."
        )


# =====================================================
# GET CONVERSATION MESSAGES
# =====================================================

@router.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    conversation = db.query(ChatConversation).filter(
        ChatConversation.id == conversation_id,
        ChatConversation.auth_user_id == current_user["user_id"]
    ).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    messages = db.query(ChatMessage).filter(
        ChatMessage.conversation_id == conversation_id
    ).order_by(
        ChatMessage.created_at.asc(),
        ChatMessage.id.asc()
    ).all()

    return {
        "conversation_id": conversation_id,
        "total_messages": len(messages),

        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "created_at": (
                    message.created_at.isoformat()
                    if message.created_at else None
                )
            }
            for message in messages
        ]
    }
