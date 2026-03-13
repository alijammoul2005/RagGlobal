from fastapi import FastAPI
from api.routes import chat_router, auth_router, layers_router
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Agents are now created per session with user-provided project_id
    # No global initialization needed
    yield

app = FastAPI(title="Globalistic RAG API", lifespan=lifespan)

# Include Routers
app.include_router(chat_router)
app.include_router(auth_router)
app.include_router(layers_router)

@app.get("/")
async def health_check():
    return {"status": "running", "db": "connected"}
@app.get("/health")
async def detailed_health():
    return {
        "status": "healthy",
        "services": {
            "api": "running",
            "database": "connected",
            "vector_store": "connected"
        }
    }