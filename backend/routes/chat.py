
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import ChatConversation, ChatMessage
from backend.services.embedding_service import generate_embedding
from backend.services.ai_service import generate_answer


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/chat",
    tags=["RAG Chatbot"]
)


# =====================================================
# 1. REQUEST MODELS
# =====================================================

class ConversationRequest(BaseModel):
    title: str | None = Field(default="New Chat", max_length=255)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    document_id: str = Field(min_length=1)


# =====================================================
# 2. CREATE CONVERSATION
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
# 3. ASK QUESTION USING RAG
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

        logger.info("=" * 60)
        logger.info("DOCUMIND AI CHAT REQUEST")
        logger.info("QUESTION: %s", question)
        logger.info("DOCUMENT ID: %s", request.document_id)

        # ---------------------------------------------
        # VERIFY CONVERSATION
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
                "document_id": request.document_id,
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
        # LOAD RECENT CONVERSATION HISTORY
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
            "CONVERSATION HISTORY MESSAGES: %s",
            len(conversation_history)
        )

        # ---------------------------------------------
        # GENERATE QUESTION EMBEDDING
        # ---------------------------------------------

        embedding = generate_embedding(question)

        vector_string = "[" + ",".join(
            str(value) for value in embedding
        ) + "]"

        # ---------------------------------------------
        # HYBRID DOCUMENT RETRIEVAL
        # ---------------------------------------------

        sql_query = text("""
            WITH vector_results AS (
                SELECT
                    dc.id AS chunk_id,
                    1 - (
                        de.embedding <=> CAST(:embedding AS vector)
                    ) AS vector_score
                FROM document_embeddings de
                JOIN document_chunks dc
                    ON dc.id = de.chunk_id
                WHERE de.document_id = CAST(:document_id AS uuid)
                ORDER BY
                    de.embedding <=> CAST(:embedding AS vector)
                LIMIT 40
            ),

            keyword_results AS (
                SELECT
                    dc.id AS chunk_id,
                    ts_rank(
                        to_tsvector('simple', dc.content),
                        plainto_tsquery('simple', :question)
                    ) AS keyword_score
                FROM document_chunks dc
                WHERE dc.document_id = CAST(:document_id AS uuid)
                  AND to_tsvector('simple', dc.content)
                      @@ plainto_tsquery('simple', :question)
                ORDER BY keyword_score DESC
                LIMIT 40
            ),

            combined_results AS (
                SELECT
                    chunk_id,
                    MAX(vector_score) AS vector_score,
                    MAX(keyword_score) AS keyword_score
                FROM (
                    SELECT
                        chunk_id,
                        vector_score,
                        0.0 AS keyword_score
                    FROM vector_results

                    UNION ALL

                    SELECT
                        chunk_id,
                        0.0 AS vector_score,
                        keyword_score
                    FROM keyword_results
                ) candidates
                GROUP BY chunk_id
            )

            SELECT
                d.id AS document_id,
                d.original_filename AS filename,
                dc.id AS chunk_id,
                dc.content AS content,
                dc.page_number AS page_number,
                cr.vector_score AS similarity,
                (
                    0.70 * GREATEST(cr.vector_score, 0)
                    +
                    0.30 * cr.keyword_score
                ) AS relevance_score

            FROM combined_results cr

            JOIN document_chunks dc
                ON dc.id = cr.chunk_id

            JOIN documents d
                ON d.id = dc.document_id

            WHERE d.owner_auth_id = :user_id
              AND d.id = CAST(:document_id AS uuid)

            ORDER BY relevance_score DESC
            LIMIT 40
        """)

        results = db.execute(
            sql_query,
            {
                "embedding": vector_string,
                "question": question,
                "user_id": user_id,
                "document_id": request.document_id
            }
        ).mappings().all()

        logger.info("RETRIEVED CHUNK COUNT: %s", len(results))

        # ---------------------------------------------
        # BUILD PAGE-DIVERSE CONTEXT
        # ---------------------------------------------

        
        # ---------------------------------------------
        # BUILD COMPACT, PAGE-DIVERSE CONTEXT
        # ---------------------------------------------

        sources = []
        context_parts = []

        seen_chunks = set()
        page_counts = {}

        MAX_CONTEXT_CHUNKS = 4
        MAX_CHUNKS_PER_PAGE = 2
        MAX_CHARS_PER_CHUNK = 450

        for result in results:

            chunk_id = str(result["chunk_id"])
            page_number = result["page_number"]

            if chunk_id in seen_chunks:
                continue

            if page_counts.get(page_number, 0) >= MAX_CHUNKS_PER_PAGE:
                continue

            content = (result["content"] or "").strip()

            if not content:
                continue

            # Keep each evidence chunk compact.
            content = content[:MAX_CHARS_PER_CHUNK]

            seen_chunks.add(chunk_id)

            page_counts[page_number] = (
                page_counts.get(page_number, 0) + 1
            )

            source_number = len(sources) + 1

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
                "chunk_id": chunk_id,
                "similarity": (
                    round(float(result["similarity"]), 4)
                    if result["similarity"] is not None
                    else None
                ),
                "relevance_score": (
                    round(float(result["relevance_score"]), 4)
                    if result["relevance_score"] is not None
                    else None
                )
            })

            if len(sources) >= MAX_CONTEXT_CHUNKS:
                break

        context = "\n\n".join(context_parts)


        logger.info("RETRIEVED CONTEXT LENGTH: %s", len(context))
        logger.info(
            "RETRIEVED SOURCE PAGES: %s",
            [source["page_number"] for source in sources]
        )

        # ---------------------------------------------
        # GENERATE ANSWER USING SARVAM AI
        # ---------------------------------------------

        if not context_parts:

            answer = (
                "I couldn't find relevant information "
                "in the selected document. "
                "Try asking a different question."
            )

        else:
            logger.info("CHAT QUESTION: %s", question)
            logger.info("CHAT CONTEXT:\n%s", context)
            logger.info("CHAT CONTEXT LENGTH: %s", len(context))
            answer = generate_answer(
                question=question,
                context=context,
                conversation_history=conversation_history
            )

            if not isinstance(answer, str) or not answer.strip():
                logger.error("AI returned an empty answer.")

                answer = (
                    "I found relevant information in your document, "
                    "but couldn't generate a reliable answer. "
                    "Please try rephrasing your question."
                )

        logger.info("GENERATED ANSWER: %s", answer)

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

        conversation.updated_at = text("NOW()")

        db.commit()

        logger.info("CHAT RESPONSE SAVED SUCCESSFULLY")
        logger.info("=" * 60)

        return {
            "message": "Answer generated successfully",
            "conversation_id": conversation_id,
            "document_id": request.document_id,
            "question": question,
            "answer": answer,
            "sources": sources
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        logger.exception("RAG CHAT REQUEST FAILED")

        raise HTTPException(
            status_code=500,
            detail="Chat request failed. Check backend logs."
        )


# =====================================================
# 4. LIST USER CONVERSATIONS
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
# 5. DELETE ONE CONVERSATION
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
# 6. DELETE ALL USER CONVERSATIONS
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
# 7. GET CONVERSATION MESSAGES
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
