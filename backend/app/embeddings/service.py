import asyncio
from sentence_transformers import SentenceTransformer
from app.core.config import settings

class EmbeddingService:
    _model = None

    @classmethod
    def get_model(cls):
        if cls._model is None:
            # Load the model only once
            cls._model = SentenceTransformer(settings.EMBEDDING_MODEL)
        return cls._model

    @classmethod
    async def embed_text_async(cls, text: str) -> list[float]:
        # Run synchronous blocking CPU bound encode in a threadpool
        return await asyncio.to_thread(cls.embed_text, text)

    @classmethod
    def embed_text(cls, text: str) -> list[float]:
        model = cls.get_model()
        embedding = model.encode(text, convert_to_numpy=True)
        return embedding.tolist()

    @classmethod
    async def embed_documents_async(cls, texts: list[str]) -> list[list[float]]:
        # Run synchronous blocking CPU bound encode in a threadpool
        return await asyncio.to_thread(cls.embed_documents, texts)

    @classmethod
    def embed_documents(cls, texts: list[str]) -> list[list[float]]:
        model = cls.get_model()
        embeddings = model.encode(texts, convert_to_numpy=True)
        return embeddings.tolist()
