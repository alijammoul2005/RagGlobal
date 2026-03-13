"""
API module containing models, schemas, core logic, and endpoints.

Provides:
- Models: Database models (Layer, User, ChatSession, etc.)
- Core: Business logic (RAG, database, layer service)
- Schemas: Pydantic validation schemas
- Endpoints: FastAPI routers (chat, auth, layers)
"""
from api.routes import chat_router, auth_router, layers_router
from api.models import Base, Layer, User, ChatSession, ChatMessage, LangchainCollection, LangchainEmbedding
from api.core import get_db, get_vector_store, init_db, query_with_metadata, LayerService

__all__ = [
    # Endpoints
    "chat_router",
    "auth_router",
    "layers_router",
    # Models
    "Base",
    "Layer",
    "User",
    "ChatSession",
    "ChatMessage",
    "LangchainCollection",
    "LangchainEmbedding",
    # Core
    "get_db",
    "get_vector_store",
    "init_db",
    "query_with_metadata",
    "LayerService",
]

