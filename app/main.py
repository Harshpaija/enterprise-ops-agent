import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse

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
    try:
        init_db()
    except Exception as e:
        logger.warning(f"Database schema initialization deferred: {e}")

    try:
        init_qdrant_collection()
    except Exception as e:
        logger.warning(f"Qdrant collection initialization deferred: {e}")

    yield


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


@app.get("/", response_class=HTMLResponse)
async def root_dashboard():
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Enterprise Sales & Operations Intelligence Agent</title>
        <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
        <style>
            :root {
                --bg: #090d16;
                --panel: #111827;
                --panel-hover: #1f2937;
                --border: #1f293d;
                --accent: #3b82f6;
                --accent-glow: rgba(59, 130, 246, 0.25);
                --success: #10b981;
                --text: #f8fafc;
                --muted: #94a3b8;
                --code-bg: #030712;
            }
            * { box-sizing: border-box; margin: 0; padding: 0; }
            body { font-family: 'Plus Jakarta Sans', sans-serif; background: var(--bg); color: var(--text); padding: 40px 20px; line-height: 1.6; }
            .container { max-width: 1040px; margin: 0 auto; }
            .header { margin-bottom: 32px; display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 16px; }
            .badge-live { display: inline-flex; align-items: center; gap: 6px; background: rgba(16, 185, 129, 0.15); color: #34d399; font-size: 13px; font-weight: 700; padding: 6px 14px; border-radius: 9999px; border: 1px solid rgba(16, 185, 129, 0.3); }
            .badge-live::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: #10b981; box-shadow: 0 0 10px #10b981; }
            h1 { font-size: 30px; font-weight: 800; letter-spacing: -0.02em; margin-top: 12px; color: #fff; }
            p.lead { color: var(--muted); font-size: 15px; margin-top: 6px; max-width: 680px; }
            
            .nav-links { display: flex; gap: 10px; margin-top: 10px; }
            .nav-btn { display: inline-flex; align-items: center; gap: 8px; background: var(--panel); border: 1px solid var(--border); color: #e2e8f0; font-size: 13px; font-weight: 600; padding: 8px 16px; border-radius: 8px; text-decoration: none; transition: all 0.2s; }
            .nav-btn:hover { background: var(--panel-hover); border-color: var(--accent); color: #fff; }
            .nav-btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; box-shadow: 0 0 20px var(--accent-glow); }
            .nav-btn.primary:hover { background: #2563eb; }

            .stats-bar { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-bottom: 28px; }
            .stat-card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; }
            .stat-label { font-size: 12px; text-transform: uppercase; font-weight: 700; letter-spacing: 0.05em; color: var(--muted); margin-bottom: 4px; }
            .stat-value { font-size: 20px; font-weight: 800; color: #fff; }
            .stat-desc { font-size: 12px; color: var(--muted); margin-top: 4px; }

            .app-card { background: var(--panel); border: 1px solid var(--border); border-radius: 16px; padding: 28px; box-shadow: 0 20px 40px rgba(0,0,0,0.4); margin-bottom: 28px; }
            .section-title { font-size: 17px; font-weight: 700; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }
            
            .sample-queries { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
            .sample-pill { background: rgba(59, 130, 246, 0.1); border: 1px solid rgba(59, 130, 246, 0.25); color: #93c5fd; font-size: 12px; font-weight: 600; padding: 6px 12px; border-radius: 9999px; cursor: pointer; transition: all 0.15s; }
            .sample-pill:hover { background: rgba(59, 130, 246, 0.25); color: #fff; }

            textarea { width: 100%; height: 95px; background: var(--code-bg); border: 1px solid var(--border); border-radius: 10px; color: #f1f5f9; padding: 14px; font-family: inherit; font-size: 14px; resize: vertical; margin-bottom: 16px; outline: none; transition: border-color 0.2s; }
            textarea:focus { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent-glow); }

            .actions { display: flex; justify-content: space-between; align-items: center; }
            .btn-run { background: linear-gradient(135deg, #2563eb, #1d4ed8); color: #fff; border: none; font-size: 14px; font-weight: 700; padding: 12px 28px; border-radius: 10px; cursor: pointer; box-shadow: 0 4px 15px rgba(37, 99, 235, 0.35); transition: all 0.2s; }
            .btn-run:hover { opacity: 0.95; transform: translateY(-1px); }
            .btn-run:active { transform: translateY(0); }

            .pipeline { display: none; margin-top: 24px; padding: 16px; background: var(--code-bg); border: 1px solid var(--border); border-radius: 10px; }
            .pipeline-title { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); margin-bottom: 12px; }
            .nodes-trail { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
            .node-chip { font-size: 12px; font-family: 'JetBrains Mono', monospace; background: var(--panel); padding: 4px 10px; border-radius: 6px; border: 1px solid var(--border); color: #38bdf8; }

            .output-container { display: none; margin-top: 24px; }
            .tabs { display: flex; gap: 6px; border-bottom: 1px solid var(--border); margin-bottom: 16px; }
            .tab-btn { background: none; border: none; color: var(--muted); padding: 8px 16px; font-size: 13px; font-weight: 700; cursor: pointer; border-bottom: 2px solid transparent; }
            .tab-btn.active { color: #fff; border-bottom-color: var(--accent); }
            
            .tab-pane { display: none; background: var(--code-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; font-size: 13px; }
            .tab-pane.active { display: block; }
            .tab-pane pre { font-family: 'JetBrains Mono', monospace; font-size: 12px; overflow-x: auto; color: #cbd5e1; }
            .answer-markdown { font-size: 14px; color: #f1f5f9; white-space: pre-wrap; line-height: 1.7; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <div>
                    <span class="badge-live">Backend Server Active & Listening</span>
                    <h1>Enterprise Sales & Operations Intelligence Agent</h1>
                    <p class="lead">Hybrid Multi-Agent architecture combining Text-to-SQL (PostgreSQL), Contract RAG (Qdrant), and Deterministic Analytics (pandas).</p>
                </div>
                <div class="nav-links">
                    <a href="/docs" target="_blank" class="nav-btn primary">Interactive Swagger UI</a>
                    <a href="/redoc" target="_blank" class="nav-btn">ReDoc Specs</a>
                    <a href="/health" target="_blank" class="nav-btn">Health JSON</a>
                </div>
            </div>

            <div class="stats-bar">
                <div class="stat-card">
                    <div class="stat-label">Relational Database</div>
                    <div class="stat-value">5,000 Records</div>
                    <div class="stat-desc">5 Vendors, 20 Products, Orders Q1–Q4</div>
                </div>
                <div class="stat-card">
                    <div class="stat-label">Contract Knowledge Base</div>
                    <div class="stat-value">5 SLA Agreements</div>
                    <div class="stat-desc">45 Embeddings (FastEmbed + Qdrant)</div>
                </div>
                <div class="stat-card">
                    <div class="stat-label">Safety & Guardrails</div>
                    <div class="stat-value">sqlglot AST</div>
                    <div class="stat-desc">Zero LLM Math & LIMIT 100 Enforced</div>
                </div>
            </div>

            <div class="app-card">
                <div class="section-title">Run Live Multi-Agent Operational Query</div>
                <p style="font-size: 13px; color: var(--muted); margin-bottom: 12px;">Select an enterprise operational scenario or type your own prompt below:</p>
                
                <div class="sample-queries">
                    <span class="sample-pill" onclick="setQuery('Calculate the liquidated damages and SLA breach penalties across all delayed shipments for SwiftFreight.')">SwiftFreight SLA Penalties (Hybrid)</span>
                    <span class="sample-pill" onclick="setQuery('Calculate the total claimable liquidated damages for Apex Logistics in 2026.')">Apex Logistics Penalties (Hybrid)</span>
                    <span class="sample-pill" onclick="setQuery('What are our total sales revenues and total units sold broken down by product category?')">Category Revenues (SQL-only)</span>
                    <span class="sample-pill" onclick="setQuery('What is the contractual grace period, penalty percentage, and quarterly liability cap for NovaSupply in their agreement?')">NovaSupply Contract Terms (RAG-only)</span>
                </div>

                <textarea id="promptInput">Calculate the liquidated damages and SLA breach penalties across all delayed shipments for SwiftFreight.</textarea>

                <div class="actions">
                    <button class="btn-run" id="runBtn" onclick="executeLiveQuery()">Run Multi-Agent Query</button>
                    <span id="statusIndicator" style="font-size: 13px; color: var(--muted);"></span>
                </div>

                <div class="pipeline" id="pipelineBox">
                    <div class="pipeline-title">Agent Execution Trace</div>
                    <div class="nodes-trail" id="nodesTrail"></div>
                </div>

                <div class="output-container" id="outputContainer">
                    <div class="tabs">
                        <button class="tab-btn active" onclick="switchTab('answerTab', this)">Executive Answer</button>
                        <button class="tab-btn" onclick="switchTab('sqlTab', this)">Generated SQL Query</button>
                        <button class="tab-btn" onclick="switchTab('analyticsTab', this)">Deterministic Math (pandas)</button>
                        <button class="tab-btn" onclick="switchTab('citationsTab', this)">Dual Citations</button>
                    </div>

                    <div id="answerTab" class="tab-pane active">
                        <div class="answer-markdown" id="answerContent"></div>
                    </div>
                    <div id="sqlTab" class="tab-pane">
                        <pre><code id="sqlContent"></code></pre>
                    </div>
                    <div id="analyticsTab" class="tab-pane">
                        <pre><code id="analyticsContent"></code></pre>
                    </div>
                    <div id="citationsTab" class="tab-pane">
                        <pre><code id="citationsContent"></code></pre>
                    </div>
                </div>
            </div>
        </div>

        <script>
            function setQuery(text) {
                document.getElementById('promptInput').value = text;
            }

            function switchTab(tabId, btn) {
                document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
                document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
                btn.classList.add('active');
                document.getElementById(tabId).classList.add('active');
            }

            async function executeLiveQuery() {
                const question = document.getElementById('promptInput').value.trim();
                const runBtn = document.getElementById('runBtn');
                const status = document.getElementById('statusIndicator');
                const pipelineBox = document.getElementById('pipelineBox');
                const nodesTrail = document.getElementById('nodesTrail');
                const outputContainer = document.getElementById('outputContainer');

                if (!question) return;

                runBtn.disabled = true;
                runBtn.textContent = 'Processing...';
                status.textContent = '1/2 Generating JWT auth token...';
                pipelineBox.style.display = 'block';
                nodesTrail.innerHTML = '<span class="node-chip">Authenticating...</span>';

                try {
                    // 1. JWT Token
                    const tokenResp = await fetch('/auth/token', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ username: 'web_ops_dashboard' })
                    });
                    const tokenData = await tokenResp.json();
                    const token = tokenData.access_token;

                    status.textContent = '2/2 Executing LangGraph workflow...';

                    // 2. Query Agent
                    const queryResp = await fetch('/query', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'Authorization': 'Bearer ' + token
                        },
                        body: JSON.stringify({
                            question: question,
                            thread_id: 'web_session_' + Date.now()
                        })
                    });

                    const data = await queryResp.json();

                    // Render Pipeline Nodes
                    nodesTrail.innerHTML = '';
                    if (data.execution_trace && data.execution_trace.length > 0) {
                        data.execution_trace.forEach((node, idx) => {
                            const chip = document.createElement('span');
                            chip.className = 'node-chip';
                            chip.textContent = (idx + 1) + '. ' + node;
                            nodesTrail.appendChild(chip);
                        });
                    }

                    // Render Tabs
                    document.getElementById('answerContent').textContent = data.answer || 'No answer generated.';
                    document.getElementById('sqlContent').textContent = data.sql_query || '-- No SQL query generated for this path.';
                    document.getElementById('analyticsContent').textContent = JSON.stringify(data.analytics_results, null, 2);
                    document.getElementById('citationsContent').textContent = JSON.stringify(data.citations, null, 2);

                    outputContainer.style.display = 'block';
                    status.textContent = 'Done!';
                } catch (err) {
                    status.textContent = 'Failed: ' + err;
                } finally {
                    runBtn.disabled = false;
                    runBtn.textContent = 'Run Multi-Agent Query';
                }
            }
        </script>
    </body>
    </html>
    """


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
