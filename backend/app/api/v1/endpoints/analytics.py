from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.database.connection import get_db
from app.database.models import QueryLog, RetrievalLog
from app.api.v1.auth import verify_admin_key

router = APIRouter()

@router.get("/overview")
async def get_overview(db: AsyncSession = Depends(get_db), admin: str = Depends(verify_admin_key)):
    # Basic counts
    total_query = select(func.count(QueryLog.id))
    answerable_query = select(func.count(QueryLog.id)).where(QueryLog.is_answerable == True)
    unanswered_query = select(func.count(QueryLog.id)).where(QueryLog.is_refusal == True)
    
    # Latencies (avg)
    avg_latency = select(
        func.avg(QueryLog.response_time_ms),
        func.avg(QueryLog.embedding_time_ms),
        func.avg(QueryLog.retrieval_time_ms),
        func.avg(QueryLog.reranking_time_ms),
        func.avg(QueryLog.llm_time_ms)
    )
    
    total = await db.scalar(total_query)
    answerable = await db.scalar(answerable_query)
    unanswered = await db.scalar(unanswered_query)
    
    latencies = (await db.execute(avg_latency)).first()
    
    refusal_rate = (unanswered / total * 100) if total and total > 0 else 0.0
    
    # Also get total tokens used across all queries
    total_tokens_query = select(func.sum(QueryLog.total_tokens))
    total_tokens = await db.scalar(total_tokens_query)
    
    return {
        "total_queries": total,
        "answerable_queries": answerable,
        "unanswered_queries": unanswered,
        "refusal_rate_percent": round(refusal_rate, 2),
        "total_tokens_used": total_tokens or 0,
        "average_latencies_ms": {
            "total_response": round(latencies[0], 2) if latencies and latencies[0] else 0,
            "embedding": round(latencies[1], 2) if latencies and latencies[1] else 0,
            "retrieval": round(latencies[2], 2) if latencies and latencies[2] else 0,
            "reranking": round(latencies[3], 2) if latencies and latencies[3] else 0,
            "llm": round(latencies[4], 2) if latencies and latencies[4] else 0
        }
    }

@router.get("/unanswered")
async def get_unanswered_questions(db: AsyncSession = Depends(get_db), admin: str = Depends(verify_admin_key)):
    query = select(QueryLog.id, QueryLog.question, QueryLog.created_at) \
            .where(QueryLog.is_refusal == True) \
            .order_by(desc(QueryLog.created_at)) \
            .limit(50)
            
    results = await db.execute(query)
    return [{"id": str(r.id), "question": r.question, "timestamp": r.created_at} for r in results]

@router.get("/query/{query_id}")
async def get_query_details(query_id: str, db: AsyncSession = Depends(get_db), admin: str = Depends(verify_admin_key)):
    q = await db.get(QueryLog, query_id)
    if not q:
        raise HTTPException(status_code=404, detail="Query not found")
        
    retrievals = await db.execute(
        select(RetrievalLog).where(RetrievalLog.query_log_id == q.id).order_by(RetrievalLog.retrieval_rank)
    )
    
    r_logs = []
    for r in retrievals.scalars():
        r_logs.append({
            "chunk_id": str(r.chunk_id) if r.chunk_id else None,
            "document": r.document_filename,
            "page": r.page_number,
            "vector_score": round(r.vector_score, 4) if r.vector_score else None,
            "reranker_score": round(r.reranker_score, 4) if r.reranker_score else None,
            "retrieval_rank": r.retrieval_rank,
            "is_final_selected": r.is_final_selected
        })
        
    return {
        "id": str(q.id),
        "question": q.question,
        "answer": q.answer,
        "is_answerable": q.is_answerable,
        "response_time_ms": q.response_time_ms,
        "tokens": {
            "input": q.input_tokens,
            "output": q.output_tokens,
            "total": q.total_tokens
        },
        "retrieved_chunks": r_logs
    }
