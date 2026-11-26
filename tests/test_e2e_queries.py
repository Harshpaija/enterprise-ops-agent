import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.auth import create_access_token

client = TestClient(app)


@pytest.fixture
def auth_headers():
    token = create_access_token({"sub": "test_ops_manager"})
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "postgres" in data
    assert "qdrant" in data


def test_auth_token_issuance():
    response = client.post("/auth/token", json={"username": "ops_user"})
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_query_unauthorized():
    response = client.post("/query", json={"question": "What is our revenue?"})
    assert response.status_code in (401, 403)


def test_query_sql_path(auth_headers):
    payload = {
        "question": "What are our total sales revenues by product category in the orders database?",
        "thread_id": "test_thread_sql"
    }
    response = client.post("/query", json=payload, headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert "execution_trace" in data
    assert "router_node" in data["execution_trace"]
    assert "synthesizer_node" in data["execution_trace"]
    assert len(data["answer"]) > 0


def test_query_rag_path(auth_headers):
    payload = {
        "question": "What is the contractual grace period and quarterly cap for SwiftFreight in their SLA agreement?",
        "thread_id": "test_thread_rag"
    }
    response = client.post("/query", json=payload, headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert "execution_trace" in data
    assert "router_node" in data["execution_trace"]
    assert "synthesizer_node" in data["execution_trace"]


def test_query_hybrid_sla_penalty_path(auth_headers):
    payload = {
        "question": "Calculate the liquidated damages and SLA breach penalties for delayed orders by SwiftFreight.",
        "thread_id": "test_thread_hybrid"
    }
    response = client.post("/query", json=payload, headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert "execution_trace" in data
    assert "router_node" in data["execution_trace"]
    # Check that citations are present
    assert isinstance(data.get("citations"), list)


def test_query_streaming_endpoint(auth_headers):
    payload = {
        "question": "What is the penalty rate for Apex Logistics SLA breaches?",
        "thread_id": "test_thread_stream"
    }
    response = client.post("/query/stream", json=payload, headers=auth_headers)
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    content = response.text
    assert "node_update" in content or "final_result" in content
