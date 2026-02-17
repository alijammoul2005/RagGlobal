from datetime import datetime
import uuid
from sqlalchemy import Boolean, Column, DateTime, String, ForeignKey, Integer, UUID, Text, Float
from sqlalchemy.dialects.postgresql import JSON, JSONB
from sqlalchemy.orm import declarative_base, relationship
from pgvector.sqlalchemy import Vector

Base = declarative_base()


class LangchainCollection(Base):
    __tablename__ = 'langchain_pg_collection'
    uuid          = Column(UUID(as_uuid=True), primary_key=True)
    name          = Column(String, nullable=True)
    cmetadata     = Column(JSON, nullable=True)
    embeddings    = relationship("LangchainEmbedding", back_populates="collection", cascade="all, delete")


class LangchainEmbedding(Base):
    __tablename__ = 'langchain_pg_embedding'
    id = Column(UUID(as_uuid=True), primary_key=True)
    collection_id = Column(UUID(as_uuid=True), ForeignKey('langchain_pg_collection.uuid', ondelete='CASCADE'))
    embedding     = Column(Vector(1536))
    document      = Column(String, nullable=True)
    cmetadata     = Column(JSONB, nullable=True)
    custom_id     = Column(String, nullable=True)
    collection    = relationship("LangchainCollection", back_populates="embeddings")


class Layer(Base):
    __tablename__ = "layers"
    id            = Column(Integer, primary_key=True, index=True)
    layer_name    = Column(String, unique=True, nullable=False, index=True)
    p_class       = Column(String, nullable=False, index=True)
    s_class       = Column(String, nullable=False, index=True)
    description   = Column(Text, nullable=True)
    chat_sessions = relationship("ChatSession", back_populates="layer")
    #can add Layer Synonym to improve rag


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    chat_sessions = relationship("ChatSession", back_populates="user")


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, unique=True, index=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    layer_id = Column(Integer, ForeignKey("layers.id", ondelete="SET NULL"), nullable=True)
    used_layers = Column(JSONB, nullable=True)
    title = Column(String, default="New Chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="chat_sessions")
    layer = relationship("Layer", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    layer_context = Column(JSONB, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    session = relationship("ChatSession", back_populates="messages")