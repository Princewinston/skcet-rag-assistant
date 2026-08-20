<div align="center">
  <h1>College RAG Assistant</h1>
  <p><b>An AI-powered, source-grounded college knowledge assistant.</b></p>
  
  ![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
  ![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688.svg)
  ![Next.js](https://img.shields.io/badge/Next.js-Tailwind-000000.svg)
  ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791.svg)
  ![Groq](https://img.shields.io/badge/Groq-gpt--oss--120b-f55036.svg)
</div>

> Ask questions. Retrieve official college knowledge. Get grounded answers with page-level citations.

## 📌 Overview

College information is often distributed across massive handbooks, complex regulations, fee schedules, and policy PDFs. Instead of forcing students to manually search through these documents, the **College RAG Assistant** allows them to ask natural-language questions. 

The system instantly retrieves the relevant official content and generates an answer **grounded only in that retrieved context**, accompanied by direct document and page-level citations.

---

## ✨ Highlights

- 🔎 **Hybrid Semantic + Keyword Retrieval:** Fusing `pgvector` meaning-search with PostgreSQL exact-text search.
- 🎯 **CrossEncoder Reranking:** Precision ML filtering using `ms-marco-MiniLM-L-6-v2`.
- 🤖 **GPT-OSS-120B Generation:** High-speed inference routed through Groq.
- 📚 **Page-Level Source Citations:** Every claim is explicitly linked to the source PDF.
- 🛡️ **Grounded Generation:** Aggressive prompt boundaries to resist hallucinations and injection.
- 🔄 **Multi-Key Groq Fallback:** Automatic array-based API key rotation to bypass rate limits.
- 📊 **Query & Latency Analytics:** Deep telemetry tracking pipeline performance.
- 📁 **Admin Document CMS:** Dynamic uploads with automatic chunking and embedding.
- 🗑️ **Cascading Document Deletion:** Obsolete documents are instantly purged from the vector database.

---

## 🏗️ Architecture

The system utilizes an asynchronous FastAPI backend to orchestrate the ML pipeline, and a Next.js frontend for the user and administrative interfaces.

```mermaid
graph TD
    User([User Question]) --> Front[Next.js Frontend]
    Front --> API[FastAPI Backend]
    
    subgraph Document Processing
        PDF[PDF Upload] --> Parse[Text & Table Extraction]
        Parse --> Structured[Structured Table Representation]
        Structured --> Metadata[Metadata & Semantic Chunking]
        Metadata --> DocEmbed[bge-small-en Embedding]
        DocEmbed --> PG[(PostgreSQL + pgvector)]
    end
    
    subgraph Query Processing
        API --> Embed[bge-small-en Embedding]
        Embed --> PG
        
        subgraph Hybrid Retrieval
            PG -->|Vector Search| RRF[RRF Fusion]
            PG -->|Keyword Search| RRF
            PG -->|Targeted Entity Fallback| RRF
        end
        
        RRF --> S2B[Small-to-Big Aggregation]
        S2B --> Cross[CrossEncoder Reranking]
    end
    
    Cross -->|Top Context Chunks| LLM[Groq API]
    LLM --> GPT[openai/gpt-oss-120b]
    
    GPT --> Format[Grounded Answer + Citations]
    Format --> Front
```

---

## 🔍 End-to-End RAG Pipeline

When a user asks a question, the application executes the following sequence:

1. **User Query:** The student submits a question (e.g., *"What is the NAAC accreditation status?"*).
2. **Query Embedding:** The backend converts the text into a 384-dimensional vector using the local `BAAI/bge-small-en-v1.5` model.
3. **Vector Retrieval:** `pgvector` calculates cosine distance to find chunks with similar semantic meaning.
4. **Keyword Retrieval:** A PostgreSQL full-text search runs concurrently to catch exact strings (like "NAAC", "AICTE", or specific regulation codes).
5. **Reciprocal Rank Fusion (RRF):** The vector and keyword candidate lists are mathematically merged into a single ranked list.
6. **CrossEncoder Reranking:** The `cross-encoder/ms-marco-MiniLM-L-6-v2` model evaluates the query and each chunk *simultaneously*, producing a highly precise relevance score to filter out noisy initial retrieval results.
7. **Context Selection:** The absolute highest-scoring chunks are selected as context.
8. **Prompt Construction:** The chunks are packed into a strict system prompt instructing the LLM to act as a grounded assistant.
9. **LLM Generation:** `openai/gpt-oss-120b` generates the natural-language response through Groq.
10. **Citation Handling:** The response is parsed to extract bracketed page citations.
11. **Response:** The frontend receives and renders the Markdown answer.
12. **Analytics Logging:** The execution times, token counts, and retrieval scores are committed to the database.

---

## ⚙️ Core Technologies Explained

### Why Hybrid Retrieval?
Semantic/vector search is excellent when wording differs (e.g., searching "rules" and finding "regulations"). However, it struggles with exact terms. If a user asks about **"Form 12-B"**, the vector search might just return generic form documents. Keyword search guarantees that exact terms are matched. **RRF** combines both approaches, offering the best of both worlds.

### The Role of the CrossEncoder
Initial embedding retrieval is fast but imprecise—it finds potentially relevant chunks quickly. The CrossEncoder is a heavier ML model that evaluates *how relevant* each retrieved chunk actually is to the specific question. It acts as a strict quality filter before any context is passed to the LLM.

### 🤖 LLM Generation
- **Provider:** Groq
- **Model:** `openai/gpt-oss-120b`

The LLM is strictly the natural language **generation layer**. It does *not* perform document retrieval, nor is it permitted to use its own training data. The RAG system retrieves the official college content, and the LLM is instructed to refuse the answer if the provided context lacks sufficient evidence.
*(Note: The model is configured with `temperature=0.0` and `max_tokens=1024` for deterministic output without streaming).*

---

## 🔄 Groq Multi-Key Fallback

To build resilience against upstream provider rate limits (HTTP 429), the backend implements a dynamic multi-key rotation mechanism.

```text
Request
   ↓
GROQ_API_KEY_1
   ↓
429 Rate Limit?
 ┌───────┴───────┐
No              Yes
 ↓                ↓
Response      GROQ_API_KEY_2
                  ↓
                429 Rate Limit?
                  ↓
             GROQ_API_KEY_3
                  ↓
              ...etc
```

- The application automatically discovers `GROQ_API_KEY_1`, `GROQ_API_KEY_2`, etc., from the environment.
- If Key 1 hits a rate limit, the backend intercepts the error and instantly retries the exact payload against the next configured key.
- If all available keys are exhausted, the API gracefully returns an HTTP 429 to the frontend instead of an internal 500 error.
- **Note:** This handles *upstream Groq* limits. The application's own rate limiter remains entirely separate to protect the API from user abuse.

---

## 🗄️ Document Management / CMS

The Admin dashboard allows complete control over the RAG knowledge base.
- **Upload Flow:** Upload an official PDF `→` extraction `→` semantic chunking `→` embedding `→` database storage `→` immediately available to retrieval.
- **Delete Flow:** Delete a document `→` document removed `→` associated chunks and vectors cascaded/deleted `→` stale information no longer participates in retrieval.

---

## 📊 Analytics & Performance

The Analytics dashboard tracks system telemetry to help identify pipeline bottlenecks. Metrics tracked include:
- Total queries, answered vs. unanswered, and refusal rates.
- Token consumption (Input, Output, Total).
- Pipeline latency breakdown (Embedding, Retrieval, Reranking, and LLM generation).

*(Example measured latency: Embedding = 15ms, Retrieval = 34ms, Reranking = 200ms, LLM = 1315ms. Note that latency is highly dependent on system hardware, generated token count, and Groq network conditions).*

---

## 🛡️ Security
- **Secrets:** Managed purely through environment variables; never committed to source control.
- **Admin Access:** CMS endpoints are protected via an `X-Admin-Key` header.
- **Abuse Protection:** Internal application-level rate limiting (15 requests/minute).
- **Prompt-Injection Resistance:** The grounded generation prompt explicitly instructs the model to treat context as evidence, not instructions.

---

## 💻 Tech Stack

| Layer | Technology | Purpose |
|-------|------------|---------|
| **Frontend** | Next.js & Tailwind | User Interface & Admin CMS |
| **Backend** | FastAPI (Python) | API Orchestration & Async Processing |
| **Database** | PostgreSQL | Relational storage & Full-Text Search |
| **Vector Search** | `pgvector` | Cosine similarity storage |
| **Embeddings** | `bge-small-en-v1.5` | Dense vector generation |
| **Reranking** | `ms-marco-MiniLM-L-6-v2` | CrossEncoder scoring |
| **LLM** | `openai/gpt-oss-120b` | Answer generation |
| **Provider** | Groq | High-speed LLM inference |

---

## 📁 Project Structure

```text
skcet-rag-assistant/
├── backend/
│   ├── alembic/                # Database migrations
│   ├── app/
│   │   ├── api/v1/             # FastAPI routers
│   │   ├── chunking/           # Semantic splitting logic
│   │   ├── core/               # Pydantic settings & config
│   │   ├── database/           # SQLAlchemy models
│   │   ├── documents/          # Uploaded PDF file storage
│   │   ├── embeddings/         # BGE-small embedding service
│   │   ├── generation/         # Groq LLM & rotation logic
│   │   ├── ingestion/          # PDF parsing & extraction
│   │   └── reranking/          # CrossEncoder service
│   └── requirements.txt
├── frontend/                   # Next.js Application
├── scripts/                    # Utilities & Retrieval debugging tools
├── .env.example
├── .gitignore
└── README.md
```

---

## 🚀 Setup Guide

### Prerequisites
- Python 3.11+
- Node.js 18+
- PostgreSQL database (with the `pgvector` extension available)
- Groq API Key(s)

### 1. Clone & Database Setup
```bash
git clone https://github.com/Princewinston/skcet-rag-assistant.git
cd skcet-rag-assistant
```
Ensure your PostgreSQL instance is running.

### 2. Environment Configuration
Copy `.env.example` to `backend/.env`:
```bash
cp .env.example backend/.env
```
Populate `backend/.env` with your actual secrets. **Never commit this file.**

| Variable | Required | Purpose |
|----------|----------|---------|
| `GROQ_MODEL` | Yes | Groq model identifier (e.g., `openai/gpt-oss-120b`) |
| `GROQ_API_KEY_1` | Yes | Primary Groq key |
| `GROQ_API_KEY_2` | No | Fallback rate-limit key |
| `DATABASE_URL` | Yes | PostgreSQL async connection string |
| `X_ADMIN_KEY` | Yes | Admin API route protection |

### 3. Backend Startup
```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate
# Mac/Linux
source venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
*(The server executes model pre-loading during boot, taking ~2 seconds before becoming available).*

### 4. Frontend Startup
Open a new terminal window:
```bash
cd frontend
npm install
npm run dev
```
Navigate to `http://localhost:3000` to interact with the application.

---

## 📡 API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/health` | Application health and ML model status |
| `POST` | `/api/v1/chat` | Ask a RAG question |
| `GET` | `/api/v1/admin/documents` | List knowledge-base documents |
| `POST` | `/api/v1/admin/documents/upload` | Process and embed a new PDF |
| `DELETE`| `/api/v1/admin/documents/{id}` | Cascade-delete a document |
| `GET` | `/api/v1/admin/analytics/overview` | Fetch telemetry |

---

## 🛠️ Troubleshooting

### Groq 429 (Too Many Requests)
This occurs if the provider rate limits your API key. Configure `GROQ_API_KEY_2`, `GROQ_API_KEY_3`, etc., in your `.env` to enable automatic rotation. If all keys are exhausted, wait a few minutes before querying again.

### PostgreSQL Connection Error
Verify that `DATABASE_URL` in your `.env` contains valid credentials and points to a running instance. Ensure the connection string uses the `postgresql+asyncpg://` schema.

### pgvector Missing
If migrations fail, ensure you have executed `CREATE EXTENSION vector;` inside your Postgres database.

---

## ⚠️ Limitations
- **API Rate Limits:** Bound by Groq's free-tier restrictions (mitigated via rotation).
- **CPU Inference:** Embedding and reranking execute locally on the CPU.
- **Source Dependence:** The system will aggressively refuse to answer questions if the uploaded college documents do not contain the necessary information.

---

## 🗺️ Future Improvements
### Completed
- [x] Hybrid retrieval (Vector + Keyword)
- [x] Reciprocal Rank Fusion (RRF)
- [x] CrossEncoder reranking
- [x] Table-Aware structured parsing & Small-to-Big Retrieval
- [x] Page-level source citations
- [x] Dynamic document CMS with cascading deletion
- [x] Query telemetry & latency analytics
- [x] Groq multi-key rate-limit fallback

### Planned (Future Work)
- [ ] College SSO / Authentication
- [ ] GPU acceleration for local inference
- [ ] Automated retrieval evaluation suite
- [ ] Streaming WebSocket responses

---
**Author / Project Lead:** Prince Winston
