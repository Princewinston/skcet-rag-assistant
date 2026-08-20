import sys
import asyncio
from sqlalchemy import text
from app.database.connection import AsyncSessionLocal
from app.embeddings.service import EmbeddingService
from app.reranking.service import RerankingService
from app.core.config import settings

async def debug_retrieval(query: str):
    print(f"\n==========================================")
    print(f"QUERY: {query}")
    print(f"==========================================\n")
    
    query_embedding = EmbeddingService.embed_text(query)
    
    async with AsyncSessionLocal() as db:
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
                       ROW_NUMBER() OVER (ORDER BY ts_rank_cd(to_tsvector('english', c.text_content), plainto_tsquery('english', :query)) DESC) as rank,
                       ts_rank_cd(to_tsvector('english', c.text_content), plainto_tsquery('english', :query)) as fts_score
                FROM document_chunks c
                JOIN documents d ON c.document_id = d.id
                WHERE d.is_active = true 
                  AND to_tsvector('english', c.text_content) @@ plainto_tsquery('english', :query)
                ORDER BY ts_rank_cd(to_tsvector('english', c.text_content), plainto_tsquery('english', :query)) DESC
                LIMIT :top_k
            ),
            rrf AS (
                SELECT COALESCE(v.id, k.id) as id,
                       v.rank as v_rank,
                       v.vector_score,
                       k.rank as k_rank,
                       k.fts_score,
                       COALESCE(1.0 / (60 + v.rank), 0.0) + COALESCE(1.0 / (60 + k.rank), 0.0) as rrf_score
                FROM vector_search v
                FULL OUTER JOIN keyword_search k ON v.id = k.id
            )
            SELECT c.id, c.text_content, c.page_number, d.filename, r.rrf_score, r.v_rank, r.vector_score, r.k_rank, r.fts_score
            FROM rrf r
            JOIN document_chunks c ON r.id = c.id
            JOIN documents d ON c.document_id = d.id
            ORDER BY r.rrf_score DESC
            LIMIT :top_k
        """)
        
        result = await db.execute(sql, {
            "embedding": str(query_embedding),
            "query": query,
            "top_k": 20
        })
        
        candidates = []
        for row in result:
            candidates.append({
                "chunk_id": str(row.id),
                "text": row.text_content,
                "page_number": row.page_number,
                "document_name": row.filename,
                "rrf_score": row.rrf_score,
                "v_rank": row.v_rank,
                "vector_score": row.vector_score,
                "k_rank": row.k_rank,
                "fts_score": row.fts_score
            })
            
    print(f"Top 20 retrieved candidates (before reranking):\n")
    for i, c in enumerate(candidates):
        print(f"--- Rank {i+1} ---")
        print(f"Doc: {c['document_name']} (Page {c['page_number']})")
        print(f"RRF: {c['rrf_score']:.4f} | V-Rank: {c['v_rank']} (Score: {c['vector_score'] or 0:.4f}) | K-Rank: {c['k_rank']} (FTS: {c['fts_score'] or 0:.4f})")
        print(f"Text Snippet: {c['text'][:100].replace(chr(10), ' ').encode('ascii', 'ignore').decode()}...")
    
    print(f"\n==========================================")
    print(f"RERANKING TOP CANDIDATES")
    print(f"==========================================\n")
    
    reranked = RerankingService.rerank(query, candidates, top_k=20)
    
    for i, c in enumerate(reranked):
        # We will use 0.0 as an initial guessed threshold for ms-marco-MiniLM-L-6-v2
        threshold = 0.0
        keep = "KEEP" if c['rerank_score'] >= threshold else "REJECT"
        
        print(f"--- Rerank {i+1} [{keep}] ---")
        print(f"Score: {c['rerank_score']:.4f}")
        print(f"Doc: {c['document_name']} (Page {c['page_number']})")
        print(f"Text Snippet: {c['text'][:100].replace(chr(10), ' ').encode('ascii', 'ignore').decode()}...")

if __name__ == "__main__":
    query = sys.argv[1] if len(sys.argv) > 1 else "syllabus for cse"
    asyncio.run(debug_retrieval(query))
