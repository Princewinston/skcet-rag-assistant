from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.database.connection import get_db
from app.embeddings.service import EmbeddingService
from app.reranking.service import RerankingService
from app.generation.llm import GroqLLMService
from app.core.config import settings
from app.database.models import QueryLog, RetrievalLog

import time
import uuid
import re

router = APIRouter()

class ChatRequest(BaseModel):
    question: str

class Citation(BaseModel):
    document_id: str | None = None
    chunk_id: str | None = None
    document: str
    page: int | None = None
    section: str | None = None
    source_type: str = "pdf"
    source_url: str | None = None

class ChatResponse(BaseModel):
    answer: str
    grounded: bool
    sources: list[Citation]

from app.api.v1.rate_limit import verify_rate_limit

@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest, 
    db: AsyncSession = Depends(get_db),
    rate_limit: bool = Depends(verify_rate_limit)
):
    t_start = time.perf_counter()
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
        
    query = request.question
    
    try:
        t_embed_start = time.perf_counter()
        query_embedding = EmbeddingService.embed_text(query)
        t_embed_end = time.perf_counter()
        
        # Hybrid search using RRF (Reciprocal Rank Fusion)
        t_retrieval_start = time.perf_counter()
        sql = text("""
            WITH vector_search AS (
                SELECT c.id, 
                       ROW_NUMBER() OVER (ORDER BY c.embedding <=> :embedding) as rank,
                       1 - (c.embedding <=> :embedding) as vector_score
                FROM document_chunks c
                JOIN documents d ON c.document_id = d.id
                WHERE d.is_active = true
                ORDER BY c.embedding <=> :embedding
                LIMIT :top_k
            ),
            keyword_search AS (
                SELECT c.id,
                       ROW_NUMBER() OVER (ORDER BY ts_rank_cd(to_tsvector('english', c.text_content), plainto_tsquery('english', :query)) DESC) as rank
                FROM document_chunks c
                JOIN documents d ON c.document_id = d.id
                WHERE d.is_active = true 
                  AND to_tsvector('english', c.text_content) @@ plainto_tsquery('english', :query)
                ORDER BY ts_rank_cd(to_tsvector('english', c.text_content), plainto_tsquery('english', :query)) DESC
                LIMIT :top_k
            ),
            rrf AS (
                SELECT COALESCE(v.id, k.id) as id,
                       COALESCE(1.0 / (60 + v.rank), 0.0) + COALESCE(1.0 / (60 + k.rank), 0.0) as rrf_score
                FROM vector_search v
                FULL OUTER JOIN keyword_search k ON v.id = k.id
            )
            SELECT c.id, c.text_content, c.page_number, c.section, d.filename, d.id as document_id, r.rrf_score
            FROM rrf r
            JOIN document_chunks c ON r.id = c.id
            JOIN documents d ON c.document_id = d.id
            ORDER BY r.rrf_score DESC
            LIMIT :top_k
        """)
        
        result = await db.execute(sql, {
            "embedding": str(query_embedding),
            "query": query,
            "top_k": settings.TOP_K
        })
        
        candidates = []
        for row in result:
            candidates.append({
                "chunk_id": str(row.id),
                "text": row.text_content,
                "page_number": row.page_number,
                "section": row.section,
                "document_name": row.filename,
                "document_id": str(row.document_id),
                "vector_score": row.rrf_score
            })
        t_retrieval_end = time.perf_counter()
            
        # Reranking with relevance threshold applied inside the service
        t_rerank_start = time.perf_counter()
        reranked = RerankingService.rerank(query, candidates, top_k=settings.RERANK_TOP_K)
        t_rerank_end = time.perf_counter()
        
        # Build dictionary to lookup rerank scores easily
        rerank_scores = {c['chunk_id']: c.get('rerank_score') for c in reranked}
        
        # Generation
        t_llm_start = time.perf_counter()
        answer, grounded, tokens = await GroqLLMService.generate_answer(query, reranked)
        t_llm_end = time.perf_counter()
        
        sources = []
        final_chunk_ids = set()
        
        if grounded:
            # Find all explicitly cited documents in the generated answer
            normalized_answer = answer.replace('\u202f', ' ')
            cited_matches = re.findall(r'[\[【](.*?),\s*Page\s*(\d+)[\]】]', normalized_answer)
            cited_keys = {f"{doc.strip()}_{page.strip()}" for doc, page in cited_matches}
            
            seen = set()
            for c in reranked:
                key = f"{c['document_name']}_{c['page_number']}"
                is_cited = key in cited_keys
                is_highly_relevant = c.get('rerank_score', 0) > 2.0
                
                if key not in seen and (is_cited or (not cited_keys and is_highly_relevant)):
                    final_chunk_ids.add(c['chunk_id'])
                    source_url = f"http://localhost:8000/api/v1/admin/documents/{c['document_id']}/file#page={c['page_number']}"
                    sources.append(Citation(
                        document_id=c['document_id'],
                        chunk_id=c['chunk_id'],
                        document=c['document_name'],
                        page=c['page_number'],
                        section=c['section'],
                        source_type="pdf",
                        source_url=source_url
                    ))
                    seen.add(key)
        
        t_end = time.perf_counter()
        
        # --- LOGGING ---
        try:
            q_log = QueryLog(
                question=query,
                answer=answer,
                is_answerable=grounded,
                is_refusal=not grounded,
                refusal_reason="Context insufficient" if not grounded else None,
                retrieved_chunk_count=len(candidates),
                final_chunk_count=len(sources),
                response_time_ms=(t_end - t_start) * 1000,
                embedding_time_ms=(t_embed_end - t_embed_start) * 1000,
                retrieval_time_ms=(t_retrieval_end - t_retrieval_start) * 1000,
                reranking_time_ms=(t_rerank_end - t_rerank_start) * 1000,
                llm_time_ms=(t_llm_end - t_llm_start) * 1000,
                input_tokens=tokens.get("input"),
                output_tokens=tokens.get("output"),
                total_tokens=tokens.get("total")
            )
            db.add(q_log)
            await db.flush() # Get the ID
            
            # Log retrieved candidates
            for idx, c in enumerate(candidates):
                r_log = RetrievalLog(
                    query_log_id=q_log.id,
                    chunk_id=uuid.UUID(c["chunk_id"]),
                    document_id=uuid.UUID(c["document_id"]),
                    document_filename=c["document_name"],
                    page_number=c["page_number"],
                    vector_score=c.get("vector_score"),
                    reranker_score=rerank_scores.get(c["chunk_id"]),
                    retrieval_rank=idx + 1,
                    is_final_selected=c["chunk_id"] in final_chunk_ids
                )
                db.add(r_log)
                
            await db.commit()
        except Exception as log_err:
            import logging
            logging.error(f"Failed to save analytics logs: {log_err}")
            await db.rollback()
        # --- END LOGGING ---
                    
        return ChatResponse(
            answer=answer,
            grounded=grounded,
            sources=sources
        )
        
    except Exception as e:
        import logging
        logging.error(f"Error in chat endpoint: {e}")
        if str(e) == "LLM_RATE_LIMIT":
            raise HTTPException(status_code=429, detail="The AI provider is currently rate limited. Please wait a few seconds and try again.")
        raise HTTPException(status_code=500, detail="Unable to process the request right now. Please try again.")
