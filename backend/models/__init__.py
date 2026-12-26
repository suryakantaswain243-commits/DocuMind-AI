
import uuid

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Text,
    String,
    Integer,
    UniqueConstraint,
    JSON,
    Column,
    func
)

from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Uuid

from backend.database import Base


def current_time():
    return datetime.now(timezone.utc)


# 1. User Profiles
class UserProfile(Base):
    __tablename__ = "user_profiles"

    auth_user_id: Mapped[str] = mapped_column(
        String(255), primary_key=True
    )

    display_name: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_time
    )

    documents = relationship(
        "Document",
        back_populates="owner",
        cascade="all, delete-orphan"
    )

    chat_conversations = relationship(
        "ChatConversation",
        back_populates="owner",
        cascade="all, delete-orphan"
    )


# 2. Documents
class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    owner_auth_id: Mapped[str] = mapped_column(
        ForeignKey("user_profiles.auth_user_id", ondelete="CASCADE"),
        index=True
    )

    original_filename: Mapped[str] = mapped_column(String(255))

    storage_key: Mapped[str | None] = mapped_column(
        String(500), unique=True, nullable=True
    )

    content_type: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    file_size: Mapped[int] = mapped_column(BigInteger, default=0)

    page_count: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(30), default="uploaded"
    )

    category: Mapped[str] = mapped_column(
        String(100),
        default="Uncategorized",
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_time
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=current_time,
        onupdate=current_time
    )

    owner = relationship("UserProfile", back_populates="documents")

    chunks = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan"
    )

    processing_records = relationship(
        "ProcessingHistory",
        back_populates="document",
        cascade="all, delete-orphan"
    )


# 3. Document Chunks
class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True
    )

    chunk_index: Mapped[int] = mapped_column(Integer)

    page_number: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    content: Mapped[str] = mapped_column(Text)

    document = relationship("Document", back_populates="chunks")

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="uq_document_chunk_index"
        ),
    )


# 4. Processing History
class ProcessingHistory(Base):
    __tablename__ = "processing_history"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True
    )

    task_type: Mapped[str] = mapped_column(String(50))

    status: Mapped[str] = mapped_column(
        String(30), default="pending"
    )

    details: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )

    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_time
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    document = relationship(
        "Document",
        back_populates="processing_records"
    )


# 5. Document Summary
class DocumentSummary(Base):
    __tablename__ = "document_summaries"

    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True
    )

    summary_text = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# 6. Chat Conversations
class ChatConversation(Base):
    __tablename__ = "chat_conversations"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    auth_user_id: Mapped[str] = mapped_column(
        ForeignKey("user_profiles.auth_user_id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    title: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    owner = relationship(
        "UserProfile",
        back_populates="chat_conversations"
    )

    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at"
    )


# 7. Chat Messages
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("chat_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    conversation = relationship(
        "ChatConversation",
        back_populates="messages"
    )
