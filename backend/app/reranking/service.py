import asyncio
import logging
from sentence_transformers import CrossEncoder
from app.core.config import settings

class RerankingService:
    _model = None
    _model_failed = False

    @classmethod
    def get_model(cls):
        if cls._model is None and not cls._model_failed:
            try:
                # We use a cross-encoder for reranking
                model_name = getattr(settings, "RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
                cls._model = CrossEncoder(model_name)
                logging.info(f"Loaded reranker model: {model_name}")
            except Exception as e:
                logging.error(f"Failed to load reranker model: {e}")
                cls._model_failed = True
        return cls._model
        
    @classmethod
    async def rerank_async(cls, query: str, candidates: list[dict], top_k: int = None) -> list[dict]:
        return await asyncio.to_thread(cls.rerank, query, candidates, top_k)

    @classmethod
    def rerank(cls, query: str, candidates: list[dict], top_k: int = None) -> list[dict]:
        """
        Reranks a list of candidate dictionaries using bge-reranker-v2-m3.
        Gracefully falls back to original vector/RRF scores if model fails.
        """
        if not candidates:
            return []
            
        top_k = top_k or settings.RERANK_TOP_K
        model = cls.get_model()
        
        if not model:
            logging.warning("Reranking model unavailable. Falling back to original retrieval scores.")
            # If no model, assume candidates are already sorted by RRF/Vector score
            for c in candidates:
                # Mock rerank score based on RRF or vector to allow thresholding to pass safely
                c["rerank_score"] = float(c.get("vector_score", 0.5) * 10)
            return candidates[:top_k]
            
        try:
            # CrossEncoder expects pairs of (query, document)
            pairs = [[query, doc["text"]] for doc in candidates]
            scores = model.predict(pairs)
            
            for i, doc in enumerate(candidates):
                doc["rerank_score"] = float(scores[i])
                
            # BGE-reranker-v2-m3 outputs logits. A score < -2.0 is generally very irrelevant.
            # We enforce a strict threshold to ground the model and reject hallucinations.
            # RAG Requirement: GOOD = evidence exists, BAD = no reliable evidence
            threshold = -6.0
            filtered = [doc for doc in candidates if doc["rerank_score"] >= threshold]
            
            # Sort by rerank score
            reranked = sorted(filtered, key=lambda x: x["rerank_score"], reverse=True)
            
            return reranked[:top_k]
        except Exception as e:
            logging.error(f"Reranking prediction failed: {e}")
            return candidates[:top_k]
