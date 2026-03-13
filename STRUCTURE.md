# Project Structure Documentation

## Overview

RagGlobal is a production-ready RAG (Retrieval-Augmented Generation) system with intelligent agent capabilities, organized for scalability and maintainability.

---

## Directory Structure

```
RagGlobal/
├── app/                                # Main application package
│   ├── __init__.py                     # Package documentation
│   │
│   ├── agent_system/                   # 🤖 AI Agent Framework
│   │   ├── __init__.py                 # Central exports (AgentManager, agents, tools)
│   │   ├── agents/                     # Agent implementations
│   │   │   ├── __init__.py
│   │   │   ├── base.py                 # BaseAgent abstract class
│   │   │   └── react_agent.py          # ReAct (Reasoning+Acting) agent
│   │   ├── tools/                      # Tool implementations
│   │   │   ├── __init__.py
│   │   │   ├── base.py                 # BaseTool abstract class
│   │   │   └── rag_tool.py             # RAG retrieval tool
│   │   ├── infra/                      # Infrastructure/utilities
│   │   │   ├── __init__.py
│   │   │   └── tool_registry.py        # Tool management registry
│   │   └── services/                   # High-level services
│   │       ├── __init__.py
│   │       └── agent_manager.py        # Agent orchestration & routing
│   │
│   ├── api/                            # 🌐 REST API Layer
│   │   ├── __init__.py
│   │   └── endpoints/                  # API route handlers
│   │       ├── __init__.py             # Route exports
│   │       ├── chat.py                 # Chat endpoints (RAG + ReAct)
│   │       ├── auth.py                 # Authentication endpoints
│   │       └── layers.py               # Layer management endpoints
│   │
│   ├── core/                           # 💼 Business Logic Layer
│   │   ├── __pycache__/
│   │   ├── database.py                 # Database & vector store setup
│   │   ├── rag.py                      # RAG orchestration logic
│   │   └── layer_service.py            # Layer data management
│   │
│   ├── models/                         # 🗄️ Database Models
│   │   ├── __pycache__/
│   │   └── model.py                    # SQLAlchemy models (User, ChatSession, ChatMessage, Layer)
│   │
│   ├── schemas/                        # 📝 Request/Response Schemas
│   │   ├── __pycache__/
│   │   ├── auth.py                     # Auth schemas (UserCreate, Token, etc.)
│   │   ├── chat.py                     # Chat schemas (ChatRequest, ChatResponse, etc.)
│   │   └── docs.py                     # Documentation schemas
│   │
│   ├── dependencies.py                 # 🔐 Shared dependencies (auth, DB)
│   └── __pycache__/
│
├── migrations/                         # 📦 Alembic database migrations
│   ├── versions/
│   ├── env.py
│   └── script.py.mako
│
├── main.py                             # 🚀 FastAPI application entry point
├── requirements.txt                    # Python dependencies
├── Dockerfile                          # Docker container definition
├── docker-compose.yaml                 # Multi-container orchestration
├── alembic.ini                         # Alembic configuration
├── README.md                           # Project overview
└── STRUCTURE.md                        # This file

```

---

## Module Descriptions

### `agent_system/` - AI Agent Framework

**Purpose:** Manages intelligent agents that can reason and act on user queries.

#### Components:

1. **`agents/`** - Agent implementations
   - `base.py`: Abstract `BaseAgent` class defining the interface
   - `react_agent.py`: ReAct agent (Reasoning + Acting) using LangGraph
   
2. **`tools/`** - Tool implementations agents can use
   - `base.py`: Abstract `BaseTool` class
   - `rag_tool.py`: Retrieves layer data from vector store
   
3. **`infra/`** - Infrastructure
   - `tool_registry.py`: Manages available tools for agents
   
4. **`services/`** - High-level services
   - `agent_manager.py`: Single entry point for agent orchestration

**Key Flow:**
```
User Question
  ↓
AgentManager.process()
  ↓
ReActAgent.process()
  ↓
Uses registered tools (RAGTool)
  ↓
Returns answer + metadata
```

---

### `api/` - REST API Layer

**Purpose:** FastAPI application endpoints for client communication.

#### Components:

1. **`endpoints/`** - Route handlers
   - `chat.py`: Chat endpoints
     - `POST /chat/` - Direct RAG response
     - `POST /chat/agent` - ReAct agent response
     - Session management endpoints
   - `auth.py`: Authentication endpoints
     - `POST /auth/register` - Register user
     - `POST /auth/login` - Login and get tokens
     - `POST /auth/refresh` - Refresh access token
     - `GET /auth/me` - Get current user
   - `layers.py`: Admin endpoints
     - `GET /admin/layers/populate-from-api` - Fetch layers from external API
     - `GET /admin/layers/list` - List layers
     - `POST /admin/layers/refresh-embeddings` - Refresh vector embeddings

---

### `core/` - Business Logic Layer

**Purpose:** Core business logic independent of API/UI.

#### Components:

1. **`database.py`** 
   - Database connection setup (SQLAlchemy + PostgreSQL)
   - Vector store initialization (PGVector)
   - Session management

2. **`rag.py`**
   - RAG orchestration (`query_with_metadata()`)
   - Layer retrieval from vector store
   - API data fetching and formatting
   - Vector store population

3. **`layer_service.py`**
   - Layer-specific business logic
   - Data population from external APIs
   - Layer validation

---

### `models/` - Database Models

**Purpose:** SQLAlchemy ORM definitions.

#### Models:

1. **`User`** - User accounts
2. **`ChatSession`** - Chat conversation sessions
3. **`ChatMessage`** - Individual messages in sessions
4. **`Layer`** - Infrastructure layer definitions
5. **`LangchainCollection`** - Vector store metadata
6. **`LangchainEmbedding`** - Vector embeddings

---

### `schemas/` - Request/Response Schemas

**Purpose:** Pydantic models for validation and documentation.

#### Schemas:

1. **`auth.py`**
   - `UserCreate`: Registration request
   - `UserResponse`: User data response
   - `Token`: Access/refresh token response
   - `RefreshTokenRequest`: Token refresh request

2. **`chat.py`**
   - `ChatRequest`: User question + session
   - `ChatResponse`: AI answer + metadata
   - `ChatSession`: Session data
   - `ChatMessage`: Message data
   - `ChatHistory`: Session history response

3. **`docs.py`**
   - Documentation/metadata schemas

---

## Dependency Management

### `dependencies.py`

Centralized dependencies for:
- JWT authentication
- Password hashing/verification
- Database session injection
- Current user extraction from token

### Database Dependency

```python
from app.core.database import get_db

@app.get("/")
async def example(db: Session = Depends(get_db)):
    # db is automatically provided
    pass
```

### Authentication Dependency

```python
from app.dependencies import get_current_user

@app.get("/")
async def example(user: User = Depends(get_current_user)):
    # user is automatically provided if token is valid
    pass
```

---

## Data Flow Examples

### Example 1: Chat with RAG (Direct)

```
User Request: POST /chat/
  ↓
Endpoint: chat() in api/endpoints/chat.py
  ↓
Core Logic: query_with_metadata() in core/rag.py
  ↓
1. Retrieve layers from vector store
2. Fetch data from external API
3. Format context
4. Call LLM with context
  ↓
Save session to Database
  ↓
Return ChatResponse
```

### Example 2: Chat with ReAct Agent

```
User Request: POST /chat/agent/
  ↓
Endpoint: chat_agent() in api/endpoints/chat.py
  ↓
Service: AgentManager.process() in agent_system/services/agent_manager.py
  ↓
Agent: ReActAgent.process() in agent_system/agents/react_agent.py
  ↓
Agent uses RAGTool to retrieve data (tool_system/tools/rag_tool.py)
  ↓
Agent reasoning loop until answer found
  ↓
Save session to Database
  ↓
Return ChatResponse
```

---

## Adding New Features

### Add a New Agent Type (e.g., CoT - Chain of Thought)

1. Create file: `app/agent_system/agents/cot_agent.py`
2. Inherit from `BaseAgent`
3. Implement `process()` method
4. Register in `app/agent_system/services/agent_manager.py`:
   ```python
   def _setup_agents(self):
       cot_agent = CoTAgent(...)
       self.agents["cot"] = cot_agent
   ```

### Add a New Tool (e.g., Web Search)

1. Create file: `app/agent_system/tools/web_search_tool.py`
2. Inherit from `BaseTool`
3. Implement `execute()` method
4. Register in `agent_system/services/agent_manager.py`:
   ```python
   def _setup_tools(self):
       web_tool = WebSearchTool(...)
       self.tool_registry.register(web_tool)
   ```

### Add a New API Endpoint

1. Add route to appropriate file in `app/api/endpoints/`:
   - Use existing file if it's related (chat, auth, layers)
   - Or create new file
2. Create corresponding Schema in `app/schemas/`
3. Use dependencies for auth/DB: `@Depends(get_current_user)`, `@Depends(get_db)`
4. Import in `app/api/endpoints/__init__.py`

---

## Environment Variables

Key environment variables (from `.env`):

- `DATABASE_URL` - PostgreSQL connection string
- `OPENAI_API_KEY` - OpenAI API key
- `JWT_SECRET_KEY` - Secret for JWT signing
- `VECTOR_STORE_COLLECTION_NAME` - PGVector collection name

---

## Installation & Running

### Docker (Recommended)

```bash
docker-compose up
```

### Local Development

```bash
# Create virtual environment
python -m venv venv
source venv/Scripts/activate  # Windows
source venv/bin/activate      # Unix

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export DATABASE_URL=postgresql://...

# Run migrations
alembic upgrade head

# Start server
uvicorn main:app --reload
```

---

## Testing the API

### Interactive Documentation

After starting the server:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Example Requests

```bash
# Register user
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"test","email":"test@example.com","password":"securepass"}'

# Login
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test&password=securepass"

# Chat with RAG
curl -X POST http://localhost:8000/chat/ \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question":"What about the lights?"}'

# Chat with Agent
curl -X POST http://localhost:8000/chat/agent \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question":"What about the lights?"}'
```

---

## Key Design Patterns

### 1. **Abstract Base Classes** (Extensibility)
- `BaseAgent` and `BaseTool` define interfaces
- Easy to add new implementations without changing core code

### 2. **Registry Pattern** (Management)
- `ToolRegistry` manages available tools
- Central place to enable/disable/list tools

### 3. **Manager Pattern** (Orchestration)
- `AgentManager` is single entry point
- Hides complexity from API layer
- Easy to swap implementations

### 4. **Dependency Injection** (Flexibility)
- FastAPI `Depends()` for authentication, database
- Easy to test with mock dependencies

### 5. **Separation of Concerns**
- **agent_system/** - AI logic
- **api/** - HTTP handlers
- **core/** - Business logic
- **models/** - Data definitions
- **schemas/** - Validation

---

## Future Extensibility

The architecture supports:
- ✅ Adding new agent types (CoT, ToT, etc.)
- ✅ Adding new tools (web search, database queries, etc.)
- ✅ Adding new API endpoints
- ✅ Adding new database models
- ✅ Switching LLM providers
- ✅ Scaling to multiple instances (stateless design)

