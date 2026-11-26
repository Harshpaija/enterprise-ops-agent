from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field
from typing_extensions import TypedDict


class RouterDecision(BaseModel):
    needs_sql: bool = Field(description="True if structured database data (orders, shipments, products, vendors) is required.")
    needs_rag: bool = Field(description="True if unstructured contract text, SLAs, grace periods, or policy docs are required.")
    needs_analytics: bool = Field(description="True if deterministic calculations (penalties, summary stats) are required.")
    target_vendors: List[str] = Field(default_factory=list, description="Exact vendor names mentioned, if any.")
    analytics_type: Literal["none", "summary_stats", "sla_penalty"] = Field(
        default="none",
        description="Type of deterministic analytics needed: 'sla_penalty', 'summary_stats', or 'none'."
    )
    reasoning: str = Field(description="Brief explanation of the routing classification.")


class SLARuleExtraction(BaseModel):
    vendor_name: str = Field(description="Name of the logistics or freight vendor.")
    grace_period_days: int = Field(description="Contractual grace period in days before penalties accrue.")
    penalty_pct: float = Field(description="Penalty rate percentage per delayed order (e.g., 5.0 for 5.0%).")
    quarterly_cap: float = Field(description="Maximum dollar liability cap per operating quarter.")


class SLARuleList(BaseModel):
    rules: List[SLARuleExtraction] = Field(default_factory=list, description="List of extracted vendor SLA rules.")


class AgentState(TypedDict):
    question: str
    decision: Optional[Dict[str, Any]]
    sql_query: Optional[str]
    sql_results: Optional[List[Dict[str, Any]]]
    sql_error: Optional[str]
    sql_retry_count: int
    retrieved_docs: List[Dict[str, Any]]
    extracted_sla_rules: List[Dict[str, Any]]
    analytics_results: Optional[Dict[str, Any]]
    final_answer: str
    citations: List[str]
    execution_trace: List[str]
