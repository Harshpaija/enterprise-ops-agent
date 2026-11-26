from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class TokenRequest(BaseModel):
    username: str = Field(default="demo_user", description="Username for token issuance")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class QueryRequest(BaseModel):
    question: str = Field(..., description="Enterprise sales, operations, or SLA question")
    thread_id: str = Field(default="default", description="Conversation thread id for state persistence")


class QueryResponse(BaseModel):
    answer: str
    sql_query: Optional[str] = None
    citations: List[str] = Field(default_factory=list)
    analytics_results: Optional[Dict[str, Any]] = None
    execution_trace: List[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    postgres: bool
    qdrant: bool
