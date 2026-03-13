"""
Database configuration with SQLAlchemy ORM and PGVector for embeddings.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from langchain_postgres import PGVector
from langchain_openai import OpenAIEmbeddings

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@db:5432/rag_db")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============= PGVector Setup =============

def get_vector_store():
    """
    Initialize and return PGVector store for document embeddings.
    
    Returns:
        PGVector instance configured with OpenAI embeddings.
    """
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    
    return PGVector(
        connection=DATABASE_URL,
        embeddings=embeddings,
        collection_name="research_docs",
        use_jsonb=True,
    )



def init_db():
    from api.models.model import Base
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    print("Initializing database...")
    init_db()
    print("Database tables created successfully!")
