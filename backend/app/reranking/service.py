from sentence_transformers import CrossEncoder
from app.core.config import settings

class RerankingService:
    _model = None

    @classmethod
    def get_model(cls):
        if cls._model is None:
            # We use a cross-encoder for reranking
            cls._model = CrossEncoder(settings.RERANKER_MODEL)
        return cls._model

    @classmethod
    def rerank(cls, query: str, candidates: list[dict], top_k: int = None) -> list[dict]:
        """
        Reranks a list of candidate dictionaries.
        Each candidate dict must have a 'text' key.
        Returns the reranked list (sorted by score descending).
        """
        if not candidates:
            return []
            
        top_k = top_k or settings.RERANK_TOP_K
        model = cls.get_model()
        
        # CrossEncoder expects pairs of (query, document)
        pairs = [[query, doc["text"]] for doc in candidates]
        scores = model.predict(pairs)
        
        for i, doc in enumerate(candidates):
            doc["rerank_score"] = float(scores[i])
            
        # Very loose threshold to remove completely unrelated noise (-10.0)
        # but allow marginal/garbled OCR to pass to the LLM. 
        # The citation regex will guarantee irrelevant chunks are not cited.
        threshold = -10.0
        filtered = [doc for doc in candidates if doc["rerank_score"] >= threshold]
        
        # Sort by rerank score
        reranked = sorted(filtered, key=lambda x: x["rerank_score"], reverse=True)
        
        return reranked[:top_k]
