import logging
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

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    question: str
    history: list[ChatMessage] = []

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
    logging.warning(f"CHAT_TRACE: Request received for query: '{request.question}'")
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
        
    query = request.question
    is_aggregation = any(w in query.lower() for w in ["total", "how many", "all", "list", "count", "average", "maximum"])
    history_dicts = [h.model_dump() for h in request.history] if request.history else []
    
    try:
        standalone_query = await GroqLLMService.contextualize_query(query, history_dicts)
        logging.warning(f"CHAT_TRACE: Query contextualization complete. Contextualized: '{standalone_query}'. Time: {(time.perf_counter() - t_start)*1000:.1f}ms")
        
        t_embed_start = time.perf_counter()
        query_embedding = await EmbeddingService.embed_text_async(standalone_query)
        t_embed_end = time.perf_counter()
        logging.warning(f"CHAT_TRACE: Embedding complete. Time: {(t_embed_end - t_embed_start)*1000:.1f}ms")
        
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
            SELECT c.id, c.text_content, c.page_number, c.section, c.metadata, d.filename, d.id as document_id, r.rrf_score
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
        
        raw_candidates = []
        table_ids = set()
        
        for row in result:
            meta = row.metadata or {}
            tid = meta.get("table_id")
            if tid:
                table_ids.add(tid)
                
            raw_candidates.append({
                "chunk_id": str(row.id),
                "text": row.text_content,
                "page_number": row.page_number,
                "section": row.section,
                "document_name": row.filename,
                "document_id": str(row.document_id),
                "vector_score": row.rrf_score,
                "table_id": tid
            })
            
        # Small-to-Big Retrieval for tables
        candidates = []
        seen_tables = set()
        
        if table_ids:
            # Fetch all rows for these tables
            t_sql = text("""
                SELECT c.id, c.text_content, c.page_number, c.section, c.metadata, d.filename, d.id as document_id
                FROM document_chunks c
                JOIN documents d ON c.document_id = d.id
                WHERE c.metadata->>'table_id' = ANY(:table_ids)
                ORDER BY c.page_number, c.id
            """)
            t_result = await db.execute(t_sql, {"table_ids": list(table_ids)})
            
            table_groups = {}
            for row in t_result:
                tid = row.metadata.get("table_id")
                if tid not in table_groups:
                    table_groups[tid] = {
                        "chunk_id": f"table_{tid}",
                        "text_parts": [],
                        "page_number": row.page_number,
                        "section": row.section,
                        "document_name": row.filename,
                        "document_id": str(row.document_id),
                        "vector_score": 0.0 # Will be maxed below
                    }
                table_groups[tid]["text_parts"].append(row.text_content)
                
            for c in raw_candidates:
                tid = c.get("table_id")
                if tid:
                    if tid not in seen_tables:
                        seen_tables.add(tid)
                        grp = table_groups[tid]
                        # Create the composite context
                        grp["text"] = "TABLE DATA (COMPLETE):\n" + "\n".join(grp["text_parts"])
                        grp["vector_score"] = c["vector_score"] # inherit score of best chunk
                        candidates.append(grp)
                else:
                    candidates.append(c)
        else:
            candidates = raw_candidates
            
        # Entity Extraction & Targeted Retrieval
        t_retrieval_end = time.perf_counter()
        logging.warning(f"CHAT_TRACE: Retrieval complete. Retrieved {len(candidates)} candidates. Time: {(t_retrieval_end - t_retrieval_start)*1000:.1f}ms")
        
        # 1. Extract requested entities
        KNOWN_ENTITIES = ["CSE", "ECE", "MECH", "EEE", "CIVIL", "IT", "CSBS", "AI&DS", "BME", "MCT", "CCE"]
        requested_entities = []
        for ent in KNOWN_ENTITIES:
            if re.search(r'\b' + re.escape(ent) + r'\b', query, re.IGNORECASE):
                requested_entities.append(ent)
        
        # 2. Check coverage in candidates
        retrieved_entities = set()
        for c in candidates:
            for ent in requested_entities:
                if re.search(r"\b" + re.escape(ent) + r"\b", c["text"], re.IGNORECASE):
                    retrieved_entities.add(ent)
                    
        # 3. Targeted Retrieval for missing entities
        missing_entities = [ent for ent in requested_entities if ent not in retrieved_entities]
        if missing_entities:
            targeted_query = " | ".join(missing_entities)
            targeted_sql = text("""
                SELECT c.id, c.text_content, c.page_number, c.section, c.metadata, d.filename, d.id as document_id
                FROM document_chunks c
                JOIN documents d ON c.document_id = d.id
                WHERE d.is_active = true 
                  AND to_tsvector('english', c.text_content) @@ to_tsquery('english', :query)
                LIMIT 3
            """)
            t_res = await db.execute(targeted_sql, {"query": targeted_query})
            for row in t_res:
                meta = row.metadata or {}
                tid = meta.get("table_id")
                
                # If it's a table chunk we haven't seen, we should ideally expand it, but for simplicity we can just add it
                if tid and tid not in seen_tables:
                    # Fetch full table
                    exp_sql = text("""
                        SELECT c.id, c.text_content, c.page_number, c.section, c.metadata, d.filename, d.id as document_id
                        FROM document_chunks c
                        JOIN documents d ON c.document_id = d.id
                        WHERE c.metadata->>'table_id' = :tid
                        ORDER BY c.page_number, c.id
                    """)
                    exp_res = await db.execute(exp_sql, {"tid": tid})
                    parts = []
                    for erow in exp_res:
                        parts.append(erow.text_content)
                    if parts:
                        candidates.append({
                            "chunk_id": f"table_{tid}",
                            "text": "TABLE DATA (COMPLETE):\n" + "\n".join(parts),
                            "page_number": row.page_number,
                            "section": row.section,
                            "document_name": row.filename,
                            "document_id": str(row.document_id),
                            "vector_score": 0.5,
                            "table_id": tid
                        })
                        seen_tables.add(tid)
                elif not tid:
                    candidates.append({
                        "chunk_id": str(row.id),
                        "text": row.text_content,
                        "page_number": row.page_number,
                        "section": row.section,
                        "document_name": row.filename,
                        "document_id": str(row.document_id),
                        "vector_score": 0.5
                    })
                    
        # Recalculate coverage after targeted retrieval
        final_retrieved_entities = set()
        for c in candidates:
            for ent in requested_entities:
                if re.search(r'\b' + re.escape(ent) + r'\b', c["text"], re.IGNORECASE):
                    final_retrieved_entities.add(ent)
        
        coverage_percent = 0.0
        if requested_entities:
            coverage_percent = len(final_retrieved_entities) / len(requested_entities) * 100.0
            
        # Reranking with relevance threshold applied inside the service
        t_rerank_start = time.perf_counter()
        reranked = await RerankingService.rerank_async(standalone_query, candidates, top_k=settings.RERANK_TOP_K)
        t_rerank_end = time.perf_counter()
        logging.warning(f"CHAT_TRACE: Reranking complete. Kept {len(reranked)} candidates. Time: {(t_rerank_end - t_rerank_start)*1000:.1f}ms")
        
        # Build dictionary to lookup rerank scores easily
        rerank_scores = {c['chunk_id']: c.get('rerank_score') for c in reranked}
        
        # Generation
        t_llm_start = time.perf_counter()
        answer, grounded, tokens = await GroqLLMService.generate_answer(
            query=standalone_query, 
            context_chunks=reranked,
            is_aggregation=is_aggregation,
            history=history_dicts
        )
        t_llm_end = time.perf_counter()
        logging.warning(f"CHAT_TRACE: Generation complete. Time: {(t_llm_end - t_llm_start)*1000:.1f}ms")
        
        sources = []
        final_chunk_ids = set()
        
        if grounded:
            # Find all explicitly cited documents in the generated answer
            normalized_answer = answer.replace('\u202f', ' ')
            cited_matches = re.findall(r'[\[【](\d+)[\]】]', normalized_answer)
            cited_ids = {str(m) for m in cited_matches}
            
            seen = set()
            for i, c in enumerate(reranked):
                chunk_index = str(i + 1)
                key = f"{c['document_name']}_{c['page_number']}"
                is_cited = chunk_index in cited_ids
                is_highly_relevant = c.get('rerank_score', 0) > 2.0
                
                if key not in seen and (is_cited or (not cited_ids and is_highly_relevant)):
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
        
        contextualization_ms = (t_embed_start - t_start) * 1000
        embedding_ms = (t_embed_end - t_embed_start) * 1000
        retrieval_ms = (t_retrieval_end - t_retrieval_start) * 1000
        reranking_ms = (t_rerank_end - t_rerank_start) * 1000
        generation_ms = (t_llm_end - t_llm_start) * 1000
        total_ms = (t_end - t_start) * 1000
        
        logging.info(
            f"CHAT_TIMING | total_ms={total_ms:.1f} | "
            f"context_ms={contextualization_ms:.1f} | "
            f"embed_ms={embedding_ms:.1f} | "
            f"retrieval_ms={retrieval_ms:.1f} | "
            f"rerank_ms={reranking_ms:.1f} | "
            f"gen_ms={generation_ms:.1f} | "
            f"cands={len(candidates)} | "
            f"reranked={len(reranked)} | "
            f"grounded={grounded}"
        )
        
        # --- LOGGING ---
        try:
            q_log = QueryLog(
                question=query,
                answer=answer,
                is_answerable=grounded,
                is_refusal=not grounded,
                refusal_reason="Context insufficient" if not grounded else None,
                requested_entities=requested_entities,
                entity_coverage_percent=coverage_percent,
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
                cid_str = c["chunk_id"]
                try:
                    cid_uuid = uuid.UUID(cid_str) if not cid_str.startswith("table_") else None
                except:
                    cid_uuid = None
                    
                r_log = RetrievalLog(
                    query_log_id=q_log.id,
                    chunk_id=cid_uuid,
                    document_id=uuid.UUID(c["document_id"]),
                    document_filename=c["document_name"],
                    page_number=c["page_number"],
                    table_id=c.get("table_id"),
                    vector_score=c.get("vector_score"),
                    reranker_score=rerank_scores.get(c["chunk_id"]),
                    retrieval_rank=idx + 1,
                    is_final_selected=c["chunk_id"] in final_chunk_ids
                )
                db.add(r_log)
                
            await db.commit()
        except Exception as log_err:
            logging.error(f"Failed to save analytics logs: {log_err}")
            await db.rollback()
        # --- END LOGGING ---
        logging.warning(f"CHAT_TRACE: Response ready to return. Total time: {total_ms:.1f}ms")
        return ChatResponse(
            answer=answer,
            grounded=grounded,
            sources=sources
        )
        
    except Exception as e:
        logging.error(f"Error in chat endpoint: {e}")
        if str(e) == "LLM_RATE_LIMIT":
            raise HTTPException(status_code=429, detail="The AI provider is currently rate limited. Please wait a few seconds and try again.")
        raise HTTPException(status_code=500, detail="Unable to process the request right now. Please try again.")
