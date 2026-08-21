# College RAG Chatbot

An intelligent, highly accurate Retrieval-Augmented Generation (RAG) chatbot designed to answer student questions using official uploaded college documentation.

## Project Overview
This project provides a robust RAG system that prevents LLM hallucinations through strict document grounding. Students can query official college documents (like academic calendars, rules, and fee structures). The system only provides answers if sufficient evidence is retrieved from the vectorized knowledge base. If the required information is missing, the chatbot strictly refuses to answer rather than hallucinating external knowledge.

## Key Features
- **PDF/DOCX Document Ingestion:** Upload and process standard academic documents.
- **Advanced Document Parsing:** Uses Docling to extract structural semantics, headings, and layouts.
- **Complex Table Extraction:** Utilizes `pdfplumber` as a targeted fallback to accurately preserve row/column relationships in difficult, multi-spanning grid tables (like academic calendars) where standard parsers fail.
- **Structure-Aware Chunking:** Intelligently chunks text while preserving document structural context.
- **PostgreSQL + pgvector:** High-performance vector database with async support.
- **Hybrid Retrieval:** Fuses Vector Semantic Search and Keyword Search using Reciprocal Rank Fusion (RRF).
- **Cross-Encoder Reranking:** Uses BGE Reranker to dynamically filter and re-order candidate chunks before passing them to the LLM.
- **Groq LLM Generation:** High-speed inference using `openai/gpt-oss-120b` via the Groq API.
- **Strict Document Grounding:** Prompt engineering ensures the LLM only answers based on provided chunks.
- **Citation / Source Mapping:** Direct citations (e.g., `[1]`) mapped securely to exact database chunks and page numbers.
- **Conversation History:** Contextualizes follow-up questions into standalone queries.
- **Prompt-Injection Protection:** Rejects system overrides and out-of-domain conversational queries.
- **API Error & Rate Limit Handling:** Parses Groq `429 Too Many Requests` and `Retry-After` headers to intelligently manage limits and surface fast UI errors without blocking the backend.
- **Concurrent/Non-blocking Processing:** Asynchronous backend operations for high throughput.
- **Performance/Timing Logging:** Explicit `CHAT_TRACE` logs for monitoring every major pipeline stage.
- **Next.js Frontend:** Modern React app built with Tailwind CSS.

## Architecture

```mermaid
graph TD
    A[User] -->|Asks Question| B(Next.js Frontend)
    B -->|POST /api/v1/chat| C(FastAPI Backend)
    
    subgraph Document Ingestion
    D[PDF / DOCX] -->|Docling / pdfplumber| E[Structured Parser]
    E -->|Semantic Chunking| F[(PostgreSQL + pgvector)]
    end
    
    subgraph Query Pipeline
    C -->|1. Contextualize| G[Standalone Query]
    G -->|2. Embedding| H[BGE Vector]
    H -->|3. Hybrid Retrieval| F
    F -->|Vector + Keyword| I[RRF Fusion]
    I -->|Top K Candidates| J[BGE Reranker]
    J -->|High-Confidence| K[Groq LLM]
    end
    
    K -->|4. Generation| L[Grounded Answer]
    L -->|5. Citations| B
```

## The RAG Pipeline
1. **Document Upload:** Admins upload PDF/DOCX files.
2. **Parsing & Table Extraction:** 
   - Uses **Docling** for semantic structure extraction (headings, text).
   - Uses **pdfplumber** specifically for complex, merged-cell grid tables to prevent column misalignment.
   - Falls back to PyMuPDF/EasyOCR for scanned documents.
3. **Chunking:** Breaks text into semantic chunks while injecting table relationships.
4. **Embedding:** Embeds the chunks using `BAAI/bge-small-en-v1.5`.
5. **Hybrid Retrieval:** Runs a vector search (`pgvector`) and a keyword search, merging results using Reciprocal Rank Fusion (RRF).
6. **Reranking:** A local `BAAI/bge-reranker-v2-m3` cross-encoder scores the candidates and discards anything below a strict relevance threshold.
7. **Context Assembly:** Highly relevant chunks are mapped to their source document and page number.
8. **LLM Generation:** The contextualized query and chunks are sent to the Groq LLM with strict grounding instructions.
9. **Citation Resolution:** In-text bracket citations output by the LLM are mapped back to backend database chunks.
10. **Final Answer:** The verified response is returned to the frontend.

## Grounding & Security
- **Strict Instructions:** The LLM is instructed to answer *only* from retrieved evidence.
- **Unsupported Questions:** If relevant chunks are not found, or if the chunks do not contain the answer, the LLM refuses to answer.
- **Prompt Injection:** Prompts explicitly instruct the LLM to ignore system overrides, persona shifts, or out-of-domain knowledge requests.
- **Backend Citations:** Citations are enforced securely. The LLM simply outputs a chunk index, and the backend maps this to the actual document name and page number, preventing the LLM from hallucinating document sources.

## Technology Stack

| Category | Technology |
|---|---|
| **Frontend** | Next.js 16, React 19, Tailwind CSS v4, Lucide React, Shadcn UI |
| **Backend** | FastAPI (Python), Uvicorn |
| **Database** | PostgreSQL, pgvector, SQLAlchemy (async), Alembic |
| **Document Processing** | Docling, pdfplumber, PyMuPDF, EasyOCR, python-docx |
| **Embeddings** | `BAAI/bge-small-en-v1.5` |
| **Reranking** | `BAAI/bge-reranker-v2-m3` |
| **LLM** | `openai/gpt-oss-120b` (via Groq API) |

## Project Structure

```text
/
├── backend/
│   ├── alembic/            # Database migrations
│   ├── app/
│   │   ├── api/            # Endpoints (Chat, Documents, Analytics)
│   │   ├── chunking/       # Structure-aware chunking pipeline
│   │   ├── core/           # Configuration & Settings
│   │   ├── database/       # DB Connection & Models
│   │   ├── documents/      # Source documents
│   │   ├── embeddings/     # BGE Embeddings Service
│   │   ├── generation/     # Groq LLM integration & rate limits
│   │   ├── ingestion/      # Docling & pdfplumber parsing
│   │   ├── reranking/      # BGE CrossEncoder Service
│   │   └── main.py         # FastAPI Entrypoint
│   ├── tests/              # Evaluation suite & regression tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/            # Next.js Pages (Chat, Analytics, Documents)
│   │   ├── components/     # UI Components
│   │   └── lib/            # Utilities
│   └── package.json
├── docker-compose.yml
├── .gitignore
└── README.md
```

## Setup & Installation

### Backend Setup
1. **Python Virtual Environment:**
   ```bash
   cd backend
   python -m venv venv
   venv\Scripts\activate  # Windows
   # source venv/bin/activate  # Linux/Mac
   ```
2. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
3. **Database Initialization:**
   Make sure PostgreSQL is running with the `pgvector` extension (a `docker-compose.yml` is provided in the root).
   ```bash
   alembic upgrade head
   ```
4. **Environment Variables:**
   ```bash
   cp .env.example .env
   ```
   Fill in `.env` with your DB credentials and Groq API keys (see *Environment Variables* section below).
5. **Run FastAPI:**
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   *Note: The first request will download the BGE embedding and reranking models (~2.2GB) to your local cache.*

### Frontend Setup
1. **Install Dependencies:**
   ```bash
   cd frontend
   npm install
   ```
2. **Run Next.js:**
   ```bash
   npm run dev
   ```

## Environment Variables
The backend requires a `.env` file (`backend/.env`). **Never expose your actual API keys in source control.**

```env
# Groq Setup
GROQ_API_KEY=your_groq_api_key_here
GROQ_API_KEY_1=your_first_fallback_key_here
GROQ_API_KEY_2=your_second_fallback_key_here
GROQ_MODEL=openai/gpt-oss-120b

# Database Setup
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_db_password_here
POSTGRES_DB=rag_db
DATABASE_URL=postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@localhost:5433/${POSTGRES_DB}

# Security
JWT_SECRET=supersecretkey_change_me_in_production
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# Embeddings & Reranker
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
RERANKER_MODEL=BAAI/bge-reranker-v2-m3

# Configuration
TOP_K=10
RERANK_TOP_K=5
```

## API Endpoints
- `POST /api/v1/chat`
  - **Purpose:** Primary RAG chat endpoint.
  - **Request:** `{"question": "string", "history": [{"role": "user", "content": "string"}]}`
  - **Response:** `{"answer": "string", "grounded": true, "sources": [...]}`
- `POST /api/v1/admin/documents/upload`
  - **Purpose:** Upload and ingest PDF/DOCX files into the vector database.
- `GET /api/v1/admin/documents`
  - **Purpose:** List uploaded documents and their processing status.
- `GET /api/v1/admin/analytics/query-logs`
  - **Purpose:** Retrieve logs of user queries, timing traces, and chunk retrieval analytics.

## Evaluation
The project includes a comprehensive 30-question evaluation suite (`backend/tests/evaluate_rag.py`) covering:
- Factual and keyword questions
- Semantic reasoning
- Complex table extraction
- Multi-chunk reasoning
- Follow-up conversational questions
- Out-of-domain questions
- Prompt injection tests

**Evaluation Results:** In controlled local testing against the target documents, the system achieved a **93.3% true success rate**, successfully refusing out-of-domain requests while accurately answering complex tabular questions. 

*Note: This is an evaluation result, not a universal guarantee. Performance depends heavily on API rate limits, which can artificially lower evaluation scores if keys are exhausted during testing.*

## Performance
Local timing traces (`CHAT_TRACE`) show high performance for a multi-stage RAG pipeline:
- **~1.9 seconds** average latency for a single request.
- **~4.71 seconds** total time to process 5 concurrent requests.
- **~3.35 seconds** average latency under the 5-request load test.

*(These are measured local test results and will vary based on hardware, network latency, Groq API response times, and document sizes.)*

## Limitations
- **API Rate Limits:** Free-tier LLM providers like Groq have strict RPM/TPM limits which can throttle responses or trigger fast-fail `429` rejections.
- **CPU Reranking:** The `bge-reranker-v2-m3` cross-encoder runs locally; inference time scales with the number of candidate chunks and may be slower without a GPU.
- **Complex PDFs:** While `pdfplumber` dramatically improves grid table extraction, highly unstructured or visually merged tables may still lose formatting.
- **Streaming:** Token-by-token streaming to the frontend is not currently implemented.

## Future Improvements
- Token streaming for faster time-to-first-byte (TTFB).
- Broader automated continuous evaluation (CI/CD).
- Production deployment configurations (e.g., Dockerizing the frontend/backend).
- Support for additional document formats (e.g., Markdown, CSV).
- GPU acceleration for the local embedding and reranking models.
