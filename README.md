# Enterprise Sales & Operations Intelligence Agent

A production-grade, stateful multi-agent system combining **Text-to-SQL (PostgreSQL)**, **Hybrid RAG (Qdrant & PyMuPDF)**, and **deterministic analytics (`pandas`)** to answer complex enterprise sales, supply chain, and vendor operations inquiries.

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2.45%2B-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791.svg)](https://www.postgresql.org/)
[![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20Search-red.svg)](https://qdrant.tech/)

---

## 1. Architectural Principles

1. **No LLM Mental Math:** Large Language Models are strictly prohibited from performing financial calculations, sums, averages, or penalty evaluations. All numerical aggregations are executed deterministically inside `pandas` or PostgreSQL.
2. **Read-Only SQL Safety:** Every generated SQL query undergoes AST validation via `sqlglot` and executes under a read-only transaction context (`SET TRANSACTION READ ONLY`). All DDL/DML mutations (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`) and stacked query injections are blocked, with automatic row limit enforcement (`LIMIT 100`).
3. **Cyclic Self-Correction:** When generated SQL fails syntax validation or database execution, LangGraph captures the traceback error and routes back to the SQL generator (up to 3 retries) to self-heal.
4. **Strict Grounding & Dual Citations:** Every claim in synthesized responses cites its exact origin:
   - Relational database records: `[DB: orders, shipments]`
   - Contract agreements and SLAs: `[Doc: swiftfreight_sla.pdf, p. 2]`

---

## 2. Multi-Agent System Architecture

```mermaid
flowchart TD
    User([User Question]) --> API[FastAPI /query & /query/stream]
    API --> Router[Router Node: Classification & Vendor Extraction]
    
    Router -->|needs_sql| SQLGen[SQL Generator Node]
    Router -->|needs_rag only| RAG[RAG Retriever Node]
    Router -->|general/out-of-scope| Synth[Synthesizer Node]

    SQLGen --> SQLExec[SQL Executor Node]
    SQLExec -->|AST Violation / Execution Error & Retries < 3| SQLGen
    SQLExec -->|Success & needs_rag| RAG
    SQLExec -->|Success & needs_analytics| Analytics[Deterministic Analytics Node]
    SQLExec -->|Success & Direct SQL| Synth

    RAG -->|needs_analytics| Analytics
    RAG -->|Contract Q&A only| Synth

    Analytics -->|Exact Numbers & Breakdowns| Synth
    Synth --> Client([Executive Answer with Dual Citations])
```

### ASCII Workflow Diagram
```text
                          +------------------------------------+
                          |          User Question             |
                          +-----------------+------------------+
                                            |
                                            v
                          +------------------------------------+
                          |            Router Node             |
                          |  - Structured Decision             |
                          |  - Target Vendor Extraction        |
                          +--------+-----------------+---------+
                                   |                 |
                   needs_sql == True                 | needs_rag == True
                                   |                 | (and needs_sql == False)
                                   v                 v
+------------------+     +--------------------+   +---------------------+
|                  |     | SQL Generator Node |   | RAG Retriever Node  |
|  Retry Loop      |<----+ - Schema DDL       |   | - FastEmbed Vectors |
|  (Max 3 retries) |     | - Traceback error  |   | - Qdrant Top-K      |
|                  +---->+--------------------+   | - Vendor Filtering  |
+------------------+               |              | - SLA Rule Extract  |
                                   v              +----------+----------+
                         +--------------------+              |
                         | SQL Executor Node  |              |
                         | - sqlglot AST      |              |
                         | - Read-Only Tx     |              |
                         +---------+----------+              |
                                   |                         |
                                   +------------+------------+
                                                |
                                                v
                                 +------------------------------+
                                 |   Deterministic Analytics    |
                                 |   - pandas SLA Penalties     |
                                 |   - Quarterly Cap Clamping   |
                                 |   - Summary Statistics       |
                                 +--------------+---------------+
                                                |
                                                v
                                 +------------------------------+
                                 |       Synthesizer Node       |
                                 | - Strict Grounding           |
                                 | - Dual Citations             |
                                 |   [DB: ...] and [Doc: ...]   |
                                 +--------------+---------------+
                                                |
                                                v
                                 +------------------------------+
                                 |    Executive Output & SSE    |
                                 +------------------------------+
```

---

## 3. Repository Structure

```text
enterprise-ops-agent/
├── docker-compose.yml              # PostgreSQL 16 + Qdrant services with persistent volumes
├── .env.example                    # Environment variables template
├── requirements.txt                # Pinned Python dependencies
├── README.md                       # Architecture diagram, setup guide, sample queries & outputs
├── data/
│   ├── seed_db.py                  # Deterministic synthetic data generator for PostgreSQL / SQLite
│   ├── generate_docs.py            # Generates 5 matching vendor SLA & policy PDFs
│   └── raw_docs/                   # Directory storing generated PDF contracts
├── ingestion/
│   └── index_docs.py               # PyMuPDF parser + section/page chunker + Qdrant indexer
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI application (REST, SSE streaming, Auth, Health)
│   ├── config.py                   # Pydantic BaseSettings (LLM provider, DB URLs, JWT secret)
│   ├── auth.py                     # JWT creation & FastAPI Depends() verification
│   ├── models.py                   # API request/response Pydantic schemas
│   ├── db/
│   │   ├── postgres.py             # Connection pool, DDL setup, schema inspector, safe query runner
│   │   └── qdrant.py               # Qdrant collection manager, metadata-filtered search
│   ├── tools/
│   │   ├── sql_guard.py            # AST SQL validator using sqlglot
│   │   └── analytics.py            # Deterministic pandas analytics & SLA penalty calculator
│   └── agent/
│       ├── state.py                # TypedDict AgentState + structured output Pydantic models
│       ├── prompts.py              # Versioned system prompts for all agent nodes
│       ├── nodes.py                # Router, SQL, RAG, Analytics, and Synthesizer node logic
│       └── graph.py                # Compiled LangGraph StateGraph with conditional edges & checkpointer
└── tests/
    ├── test_sql_guard.py           # Tests blocking DROP/UPDATE/multi-statement SQL injections
    ├── test_analytics.py           # Tests SLA penalty & revenue variance math edge cases
    └── test_e2e_queries.py         # Integration tests across SQL-only, RAG-only, and Hybrid paths
```

---

## 4. Setup & Installation

### 1. Prerequisites
- Python 3.10+
- Docker & Docker Compose (optional; native fallback SQLite & persistent Qdrant enabled for local testing)

### 2. Virtual Environment Setup
```bash
python -m venv venv
# Linux / macOS:
source venv/bin/activate
# Windows:
.\venv\Scripts\activate

pip install -r requirements.txt
```

### 3. Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Fill in your API credentials (OpenAI, Gemini, or local Ollama).

### 4. Start Infrastructure Containers (PostgreSQL & Qdrant)
```bash
docker compose up -d
```

### 5. Generate Vendor Contracts & Seed Database
```bash
# Generate the 5 vendor SLA contract PDFs
python data/generate_docs.py

# Seed database with 5 vendors, 20 products, and 5,000 orders & shipments
python data/seed_db.py

# Ingest and embed PDF contracts into Qdrant
python ingestion/index_docs.py
```

---

## 5. Running the Application

Start the FastAPI application with Uvicorn:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive Swagger API docs available at: `http://localhost:8000/docs`

---

## 6. API Reference & Sample cURL Requests

### A. Health Check
```bash
curl -X GET "http://localhost:8000/health"
```
**Response:**
```json
{
  "status": "ok",
  "postgres": true,
  "qdrant": true
}
```

### B. Generate JWT Access Token
```bash
curl -X POST "http://localhost:8000/auth/token" \
     -H "Content-Type: application/json" \
     -d '{"username": "ops_executive"}'
```
**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsIn...",
  "token_type": "bearer"
}
```

### C. Execute Synchronous Query (Hybrid SLA Penalty Example)
```bash
curl -X POST "http://localhost:8000/query" \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer <YOUR_ACCESS_TOKEN>" \
     -d '{
       "question": "Calculate the liquidated damages and SLA breach penalties across all delayed shipments for SwiftFreight.",
       "thread_id": "session-101"
     }'
```

**Response:**
```json
{
  "answer": "### Executive SLA Penalty & Breach Liability Assessment\n\nBased on relational shipment records [DB: orders, shipments] and executed vendor agreements [Doc: swiftfreight_sla.pdf, p. 2], here is the penalty summary:\n\n- **Total Recoverable Claimable Penalties:** **$20,000.00**\n- **Total SLA-Breached Orders Subject to Penalty:** **182**\n- **Total Affected Order Revenue:** **$384,120.00**\n\n#### Vendor & Quarter Breakdown\n| Vendor | Quarter | Delay Grace | Penalty Rate | Quarterly Cap | Eligible Orders | Raw Penalty | Recoverable (Capped) | Capped? |\n|---|---|---|---|---|---|---|---|---|\n| SwiftFreight | Q1 | 0d | 7.5% | $20,000 | 45 | $28,809.00 | **$20,000.00** | Yes |",
  "sql_query": "SELECT v.vendor_name, o.order_id, o.quarter, o.total_revenue, s.promised_days, s.actual_days, s.delay_days, s.sla_breached FROM shipments s JOIN orders o ON s.order_id = o.order_id JOIN vendors v ON s.vendor_id = v.vendor_id WHERE v.vendor_name IN ('SwiftFreight') AND s.sla_breached = TRUE ORDER BY o.order_id ASC LIMIT 1000",
  "citations": [
    "DB: orders, shipments",
    "Doc: swiftfreight_sla.pdf, p. 2"
  ],
  "analytics_results": {
    "total_claimable_amount": 20000.0,
    "total_raw_amount": 28809.0,
    "total_eligible_orders": 45,
    "total_affected_revenue": 384120.0,
    "vendor_breakdown": [
      {
        "vendor_name": "SwiftFreight",
        "quarter": "Q1",
        "grace_period_days": 0,
        "penalty_percentage": 7.5,
        "quarterly_cap": 20000.0,
        "eligible_delayed_orders": 45,
        "affected_revenue": 384120.0,
        "raw_penalty": 28809.0,
        "capped_penalty": 20000.0,
        "is_capped": true
      }
    ]
  },
  "execution_trace": [
    "router_node",
    "sql_generator_node",
    "sql_executor_node",
    "rag_retriever_node",
    "analytics_node",
    "synthesizer_node"
  ]
}
```

### D. Server-Sent Events (SSE) Streaming
```bash
curl -N -X POST "http://localhost:8000/query/stream" \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer <YOUR_ACCESS_TOKEN>" \
     -d '{
       "question": "What is the penalty rate for Apex Logistics SLA breaches?",
       "thread_id": "stream-session-1"
     }'
```

**Streamed Events:**
```text
data: {"event": "node_update", "node": "router_node"}

data: {"event": "node_update", "node": "rag_retriever_node"}

data: {"event": "node_update", "node": "synthesizer_node"}

data: {"event": "final_result", "data": {"answer": "Under the Master Service Agreement [Doc: apex_logistics_sla.pdf, p. 2], Apex Logistics incurs a liquidated damages penalty of 5.0% on total order revenue for any delay exceeding the 1-day grace period, subject to a $15,000 quarterly liability cap.", ...}}
```

---

## 7. Running Tests

Run the complete test suite (25 unit and end-to-end integration tests):
```bash
python -m pytest -v
```

Test coverage includes:
- **`tests/test_sql_guard.py`:** AST sanitization, multi-statement injection blocking, mutation prevention (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`), and LIMIT enforcement.
- **`tests/test_analytics.py`:** Deterministic pandas summary statistics, grace period boundary edge cases, and quarterly liability cap clamping.
- **`tests/test_e2e_queries.py`:** Complete REST API integration covering JWT authentication, SQL-only path, RAG-only path, Hybrid SLA penalty calculation, and SSE streaming.
