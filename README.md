# College RAG Chatbot

An intelligent, grounded Retrieval-Augmented Generation (RAG) chatbot designed to answer student questions purely using official college documentation.

## Overview
This system prevents hallucinations by strictly refusing to answer questions if the evidence cannot be retrieved from the authorized knowledge base. It uses advanced hybrid search and cross-encoder reranking to intelligently process complex academic PDFs containing tables, heading hierarchies, and structural semantics.

## Architecture

**Frontend**
- Next.js (React) with Tailwind CSS
- Real-time streaming UI (mocked/instant currently)
- Direct PDF source citations linking to exact pages

**Backend**
- **Framework**: FastAPI (Python)
- **Database**: PostgreSQL with `pgvector`
- **Embedding Model**: `BAAI/bge-small-en-v1.5`
- **Reranker**: `BAAI/bge-reranker-v2-m3` (Cross-encoder)
- **LLM**: `openai/gpt-oss-120b` via Groq
- **Ingestion**: Custom PDF processing preserving tables and semantic headings

## The RAG Pipeline
1. **Contextualization**: User questions with prior chat history are rewritten into standalone queries.
2. **Hybrid Search**: Fuses Vector Semantic Search (`pgvector`) and Keyword Search using Reciprocal Rank Fusion (RRF).
3. **Reranking**: Candidate chunks are scored dynamically through a local cross-encoder model to discard irrelevant chunks.
4. **Generation**: The LLM synthesizes an answer using *only* chunks that passed a strict relevance threshold (-6.0 logit).
5. **Evaluation**: Tested internally against a 30-question dataset representing semantic, tabular, and factual queries with a 93.3% success rate against raw documents.

## Project Structure

```
├── backend/
│   ├── app/
│   │   ├── api/          # Endpoints (Chat, Documents, Analytics)
│   │   ├── chunking/     # Structure-aware chunking pipeline
│   │   ├── core/         # Config and Settings
│   │   ├── database/     # SQLAlchemy models & connection
│   │   ├── embeddings/   # Local BGE embeddings
│   │   ├── generation/   # Groq integration with fallback limits
│   │   ├── ingestion/    # PDF Parsing engine
│   │   ├── reranking/    # Local CrossEncoder
│   │   └── main.py       # FastAPI application
│   ├── tests/            # Test suite & Evaluation datasets
│   ├── alembic/          # DB Migrations
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── app/          # Next.js App Router (Chat, Analytics, Documents)
    │   └── components/   # UI components
    └── package.json
```

## Setup & Installation

### Requirements
- PostgreSQL with the `pgvector` extension installed.
- Python 3.10+
- Node.js 18+

### Environment Setup

1. **Backend Configuration**:
   ```bash
   cd backend
   cp .env.example .env
   ```
   Edit `.env` to include your Groq API keys and Postgres credentials. 

2. **Database Initialization**:
   ```bash
   pip install -r requirements.txt
   alembic upgrade head
   ```

3. **Frontend Configuration**:
   ```bash
   cd frontend
   npm install
   ```

### Running the Application

**Start the Backend**:
```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
*Note: The first launch will download the BGE embedding and reranking models (~2GB) to your local cache.*

**Start the Frontend**:
```bash
cd frontend
npm run dev
```
Navigate to `http://localhost:3000`.

## Production Hardening
- **Performance**: ML blocking operations are executed asynchronously on independent threadpools.
- **Reliability**: Uses `httpx` connection pooling and exponential backoff for Groq limits.
- **Security**: Hardcoded CORS, Rate-limiting middleware (15 requests/minute), and strict file validation. 

## Limitations & Future Improvements
- **OCR**: Current PDF extraction is optimized for text-based PDFs. Scanned image-PDFs require Tesseract which is slow without GPU acceleration.
- **Table Constraints**: Complex merged-cell tables may sometimes lose formatting during chunking.
