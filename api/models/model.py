"""
Database models using SQLAlchemy ORM.

This module defines all database tables:
- LangchainCollection: Vector store metadata
- LangchainEmbedding: Vector embeddings for documents
- Layer: Infrastructure layer definitions
- User: User accounts for authentication
- ChatSession: Chat conversation sessions
- ChatMessage: Individual messages within sessions
"""
from datetime import datetime
import uuid
from sqlalchemy import Boolean, Column, DateTime, String, ForeignKey, Integer, UUID, Text, Float
from sqlalchemy.dialects.postgresql import JSON, JSONB
from sqlalchemy.orm import declarative_base, relationship
from pgvector.sqlalchemy import Vector

Base = declarative_base()


class LangchainCollection(Base):
    """Vector store collection metadata for LangChain embeddings."""
    __tablename__ = 'langchain_pg_collection'
    
    uuid = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(String, nullable=True)
    cmetadata = Column(JSON, nullable=True)
    embeddings = relationship("LangchainEmbedding", back_populates="collection", cascade="all, delete")


class LangchainEmbedding(Base):
    """Vector embeddings for documents in the store."""
    __tablename__ = 'langchain_pg_embedding'
    
    id = Column(UUID(as_uuid=True), primary_key=True)
    collection_id = Column(UUID(as_uuid=True), ForeignKey('langchain_pg_collection.uuid', ondelete='CASCADE'))
    embedding = Column(Vector(1536))  # OpenAI embedding size
    document = Column(String, nullable=True)
    cmetadata = Column(JSONB, nullable=True)
    custom_id = Column(String, nullable=True)
    collection = relationship("LangchainCollection", back_populates="embeddings")


class Layer(Base):
    """Infrastructure layer definition.
    
    Attributes:
        id: Unique layer identifier
        layer_name: Name of the infrastructure layer (e.g., 'i_ltng_lite_3')
        p_class: Primary class/category (e.g., 'Building Lighting')
        s_class: Secondary class/subcategory (e.g., 'Lights')
        description: Detailed description for RAG retrieval
        chat_sessions: Related chat sessions for this layer
    """
    __tablename__ = "layers"
    
    id = Column(Integer, primary_key=True, index=True)
    layer_name = Column(String, unique=True, nullable=False, index=True)
    p_class = Column(String, nullable=False, index=True)
    s_class = Column(String, nullable=False, index=True)
    description = Column(Text, nullable=True)
    chat_sessions = relationship("ChatSession", back_populates="layer")


class User(Base):
    """User account for authentication and authorization.
    
    Attributes:
        id: Unique user identifier
        username: Unique username for login
        email: User email address
        hashed_password: Bcrypt hashed password
        is_active: Whether user account is active
        created_at: Account creation timestamp
        chat_sessions: User's chat sessions
    """
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    chat_sessions = relationship("ChatSession", back_populates="user")


class ChatSession(Base):
    """Chat conversation session for a user.
    
    Attributes:
        id: Unique session identifier
        session_id: UUID for session tracking
        user_id: User who owns this session
        layer_id: Primary layer this session is about
        used_layers: JSON list of layers used in this session
        title: Session title/topic
        created_at: Session creation timestamp
        updated_at: Last message timestamp
        user: Related User object
        layer: Related Layer object
        messages: Chat messages in this session
    """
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
    """Individual message within a chat session.
    
    Attributes:
        id: Unique message identifier
        session_id: Chat session this message belongs to
        role: 'user' or 'assistant'
        content: Message text content
        layer_context: JSON with layer data used in response
        timestamp: When message was created
        session: Related ChatSession object
    """
    __tablename__ = "chat_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String, nullable=False)  # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    layer_context = Column(JSONB, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    session = relationship("ChatSession", back_populates="messages")
