
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from backend.database import Base


def current_utc_time():
    return datetime.now(timezone.utc)


# =====================================================
# USER PROFILE
# =====================================================

class UserProfile(Base):
    __tablename__ = "user_profiles"

    auth_user_id = Column(String, primary_key=True)
    display_name = Column(String, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=current_utc_time
    )


# =====================================================
# DOCUMENT
# =====================================================

class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_auth_id = Column(
        String,
        ForeignKey("user_profiles.auth_user_id"),
        nullable=False
    )
    original_filename = Column(String, nullable=False)
    storage_key = Column(String, nullable=True, unique=True)
    content_type = Column(String, nullable=True)
    file_size = Column(BigInteger, nullable=False)
    page_count = Column(Integer, nullable=True)
    status = Column(String, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=current_utc_time
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=current_utc_time,
        onupdate=current_utc_time
    )
    category = Column(
        String,
        nullable=True,
        default="Uncategorized"
    )


# =====================================================
# DOCUMENT CHUNKS
# =====================================================

class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="uq_document_chunks_document_index"
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id"),
        nullable=False
    )

    chunk_index = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=True)
    content = Column(Text, nullable=False)


# =====================================================
# DOCUMENT SUMMARIES
# =====================================================

class DocumentSummary(Base):
    __tablename__ = "document_summaries"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id"),
        nullable=False,
        unique=True
    )

    summary_text = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=True,
        default=current_utc_time
    )


# =====================================================
# PROCESSING HISTORY
# =====================================================

class ProcessingHistory(Base):
    __tablename__ = "processing_history"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id"),
        nullable=False
    )

    task_type = Column(String, nullable=False)
    status = Column(String, nullable=False)
    details = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=current_utc_time
    )

    completed_at = Column(DateTime(timezone=True), nullable=True)


# =====================================================
# CHAT CONVERSATIONS
# =====================================================

class ChatConversation(Base):
    __tablename__ = "chat_conversations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    auth_user_id = Column(
        String,
        ForeignKey("user_profiles.auth_user_id"),
        nullable=False
    )

    title = Column(String, nullable=True, default="New Chat")

    created_at = Column(
        DateTime(timezone=True),
        nullable=True,
        default=current_utc_time
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=True,
        default=current_utc_time,
        onupdate=current_utc_time
    )

    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        order_by="ChatMessage.created_at"
    )


# =====================================================
# CHAT MESSAGES
# =====================================================

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    conversation_id = Column(
        BigInteger,
        ForeignKey("chat_conversations.id"),
        nullable=False
    )

    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=True,
        default=current_utc_time
    )

    conversation = relationship(
        "ChatConversation",
        back_populates="messages"
    )
