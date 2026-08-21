from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
import logging
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("Starting up: Pre-loading ML models into memory...")
    try:
        from app.embeddings.service import EmbeddingService
        from app.reranking.service import RerankingService
        EmbeddingService.get_model()
        RerankingService.get_model()
        logging.info("ML models loaded successfully.")
    except Exception as e:
        logging.error(f"Failed to load ML models during startup: {e}")
    yield
    logging.info("Shutting down...")

app = FastAPI(
    title="College RAG System API",
    description="Production-grade RAG system for college documents",
    version="1.0.0",
    lifespan=lifespan
)


# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Adjust in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.api.v1.api import api_router

app.include_router(api_router, prefix="/api/v1")

@app.get("/health")
async def health_check():
    return {"status": "ok", "message": "College RAG System API is running"}
