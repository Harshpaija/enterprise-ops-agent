import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import settings
from app.auth import create_access_token, get_current_user
from app.models import TokenRequest, TokenResponse, QueryRequest, QueryResponse, HealthResponse
from app.db.postgres import check_postgres_health, init_db
from app.db.qdrant import check_qdrant_health, init_qdrant_collection
from app.agent.graph import agent_app
from app.agent.state import AgentState

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup initialization
    try:
        init_db()
    except Exception as e:
        logger.warning(f"Database schema initialization deferred: {e}")

    try:
        init_qdrant_collection()
    except Exception as e:
        logger.warning(f"Qdrant collection initialization deferred: {e}")

    yield
    # Shutdown logic if any


app = FastAPI(
    title="Enterprise Sales & Operations Intelligence Agent",
    description="Multi-agent backend combining Text-to-SQL, Hybrid RAG, and deterministic pandas analytics",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health_check():
    pg_ok = check_postgres_health()
    qdrant_ok = check_qdrant_health()
    overall = "ok" if (pg_ok and qdrant_ok) else "degraded"
    return HealthResponse(
        status=overall,
        postgres=pg_ok,
        qdrant=qdrant_ok
    )


@app.post("/auth/token", response_model=TokenResponse)
async def generate_token(req: TokenRequest):
    if not req.username:
        raise HTTPException(status_code=400, detail="Username is required")
    token = create_access_token({"sub": req.username})
    return TokenResponse(access_token=token)


@app.post("/query", response_model=QueryResponse)
async def execute_query(req: QueryRequest, user: dict = Depends(get_current_user)):
    initial_state: AgentState = {
        "question": req.question,
        "decision": None,
        "sql_query": None,
        "sql_results": None,
        "sql_error": None,
        "sql_retry_count": 0,
        "retrieved_docs": [],
        "extracted_sla_rules": [],
        "analytics_results": None,
        "final_answer": "",
        "citations": [],
        "execution_trace": []
    }

    config = {"configurable": {"thread_id": req.thread_id}}
    result_state = agent_app.invoke(initial_state, config=config)

    return QueryResponse(
        answer=result_state.get("final_answer", ""),
        sql_query=result_state.get("sql_query"),
        citations=result_state.get("citations", []),
        analytics_results=result_state.get("analytics_results"),
        execution_trace=result_state.get("execution_trace", [])
    )


@app.post("/query/stream")
async def execute_query_stream(req: QueryRequest, user: dict = Depends(get_current_user)):
    initial_state: AgentState = {
        "question": req.question,
        "decision": None,
        "sql_query": None,
        "sql_results": None,
        "sql_error": None,
        "sql_retry_count": 0,
        "retrieved_docs": [],
        "extracted_sla_rules": [],
        "analytics_results": None,
        "final_answer": "",
        "citations": [],
        "execution_trace": []
    }

    config = {"configurable": {"thread_id": req.thread_id}}

    async def event_generator() -> AsyncGenerator[str, None]:
        final_state: dict = {}
        for event in agent_app.stream(initial_state, config=config):
            for node_name, node_output in event.items():
                final_state.update(node_output)
                msg = {
                    "event": "node_update",
                    "node": node_name
                }
                yield f"data: {json.dumps(msg)}\n\n"

        final_payload = {
            "event": "final_result",
            "data": {
                "answer": final_state.get("final_answer", ""),
                "sql_query": final_state.get("sql_query"),
                "citations": final_state.get("citations", []),
                "analytics_results": final_state.get("analytics_results"),
                "execution_trace": final_state.get("execution_trace", [])
            }
        }
        yield f"data: {json.dumps(final_payload)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
