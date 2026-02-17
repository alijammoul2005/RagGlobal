from fastapi import FastAPI
from app.routes import auth, chat, layers

app = FastAPI(title="Globalistic RAG API")

# Include Routers
app.include_router(chat.router)
app.include_router(auth.router)
app.include_router(layers.router)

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