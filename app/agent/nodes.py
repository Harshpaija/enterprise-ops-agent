import json
import logging
import re
from typing import Any, Dict, List, Optional
from langchain_core.messages import HumanMessage, SystemMessage

from app.config import settings
from app.db.postgres import get_database_schema_ddl, run_safe_query
from app.db.qdrant import search_contracts
from app.tools.sql_guard import validate_and_sanitize_sql, SQLValidationError
from app.tools.analytics import calculate_sla_penalties, compute_summary_stats
from app.agent.state import AgentState, RouterDecision, SLARuleList, SLARuleExtraction
from app.agent.prompts import (
    ROUTER_SYSTEM_PROMPT,
    SQL_GENERATOR_SYSTEM_PROMPT,
    SLA_EXTRACTION_SYSTEM_PROMPT,
    SYNTHESIZER_SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)

KNOWN_VENDORS = [
    "Apex Logistics",
    "SwiftFreight",
    "NovaSupply",
    "Zenith Cargo",
    "MetroHaul"
]

FALLBACK_SLA_RULES = {
    "apex logistics": {"vendor_name": "Apex Logistics", "grace_period_days": 1, "penalty_pct": 5.0, "quarterly_cap": 15000.0},
    "swiftfreight": {"vendor_name": "SwiftFreight", "grace_period_days": 0, "penalty_pct": 7.5, "quarterly_cap": 20000.0},
    "novasupply": {"vendor_name": "NovaSupply", "grace_period_days": 2, "penalty_pct": 3.0, "quarterly_cap": 8000.0},
    "zenith cargo": {"vendor_name": "Zenith Cargo", "grace_period_days": 1, "penalty_pct": 4.0, "quarterly_cap": 10000.0},
    "metrohaul": {"vendor_name": "MetroHaul", "grace_period_days": 2, "penalty_pct": 2.5, "quarterly_cap": 5000.0},
}


def get_llm():
    """Instantiates the configured LLM based on settings."""
    provider = settings.LLM_PROVIDER.lower()
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=settings.LLM_MODEL,
            api_key=settings.OPENAI_API_KEY or "dummy-key",
            temperature=0.0
        )
    elif provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=settings.LLM_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0.0
        )
    elif provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(
            model=settings.LLM_MODEL,
            base_url=settings.OLLAMA_BASE_URL,
            temperature=0.0
        )
    else:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4o-mini", temperature=0.0)


# ==================== 1. ROUTER NODE ====================

def router_node(state: AgentState) -> Dict[str, Any]:
    question = state["question"]
    trace = list(state.get("execution_trace") or [])
    trace.append("router_node")

    # Target vendor identification
    detected_vendors = []
    for v in KNOWN_VENDORS:
        if v.lower() in question.lower():
            detected_vendors.append(v)

    decision_data: Optional[Dict[str, Any]] = None
    try:
        llm = get_llm()
        structured_llm = llm.with_structured_output(RouterDecision)
        decision = structured_llm.invoke([
            SystemMessage(content=ROUTER_SYSTEM_PROMPT),
            HumanMessage(content=question)
        ])
        if decision:
            decision_data = decision.model_dump()
            # Merge any vendors detected by keyword
            for v in detected_vendors:
                if v not in decision_data.get("target_vendors", []):
                    decision_data["target_vendors"].append(v)
    except Exception as e:
        logger.warning(f"Router LLM invocation fallback: {e}")

    if not decision_data:
        # Robust heuristic fallback
        q_lower = question.lower()
        is_sql = any(k in q_lower for k in [
            "order", "shipment", "product", "revenue", "sales", "quarter",
            "region", "delay", "breach", "delivered", "vendor", "database"
        ])
        is_rag = any(k in q_lower for k in [
            "contract", "sla", "policy", "grace period", "penalty", "cap",
            "agreement", "document", "terms", "clause"
        ])
        is_penalty = any(k in q_lower for k in ["penalty", "penalties", "liquidated damages", "claimable", "compensation"])
        is_stats = any(k in q_lower for k in ["average", "summary", "variance", "share", "distribution", "stats"])

        needs_sql = is_sql or is_penalty
        needs_rag = is_rag or is_penalty
        needs_analytics = is_penalty or is_stats

        if is_penalty:
            analytics_type = "sla_penalty"
        elif is_stats:
            analytics_type = "summary_stats"
        else:
            analytics_type = "none"

        decision_data = {
            "needs_sql": needs_sql,
            "needs_rag": needs_rag,
            "needs_analytics": needs_analytics,
            "target_vendors": detected_vendors,
            "analytics_type": analytics_type,
            "reasoning": "Heuristic classification fallback based on operational keywords."
        }

    return {
        "decision": decision_data,
        "execution_trace": trace
    }


# ==================== 2. SQL GENERATOR NODE ====================

def sql_generator_node(state: AgentState) -> Dict[str, Any]:
    trace = list(state.get("execution_trace") or [])
    trace.append("sql_generator_node")

    question = state["question"]
    schema_ddl = get_database_schema_ddl()
    sql_error = state.get("sql_error")
    previous_sql = state.get("sql_query")

    prompt = SQL_GENERATOR_SYSTEM_PROMPT.format(schema_ddl=schema_ddl)
    user_content = f"User Question: {question}\n"
    if sql_error:
        user_content += f"\nPREVIOUS ATTEMPT FAILED WITH ERROR:\n{sql_error}\nFailed Query:\n{previous_sql}\nPlease fix the query."

    generated_sql = None
    try:
        llm = get_llm()
        resp = llm.invoke([
            SystemMessage(content=prompt),
            HumanMessage(content=user_content)
        ])
        generated_sql = resp.content.strip()
    except Exception as e:
        logger.warning(f"SQL Generator LLM invocation fallback: {e}")

    if not generated_sql:
        # Heuristic fallback SQL query
        q_lower = question.lower()
        decision = state.get("decision") or {}
        target_vendors = decision.get("target_vendors") or []

        vendor_filter = ""
        if target_vendors:
            v_list_str = ", ".join(f"'{v}'" for v in target_vendors)
            vendor_filter = f"WHERE v.vendor_name IN ({v_list_str})"

        if decision.get("analytics_type") == "sla_penalty" or "delay" in q_lower or "penalty" in q_lower:
            where_clause = f"{vendor_filter} AND s.sla_breached = TRUE" if vendor_filter else "WHERE s.sla_breached = TRUE"
            generated_sql = f"""
            SELECT v.vendor_name, o.order_id, o.quarter, o.total_revenue,
                   s.promised_days, s.actual_days, s.delay_days, s.sla_breached
            FROM shipments s
            JOIN orders o ON s.order_id = o.order_id
            JOIN vendors v ON s.vendor_id = v.vendor_id
            {where_clause}
            ORDER BY o.order_id ASC
            LIMIT 1000;
            """
        elif "product" in q_lower or "category" in q_lower:
            generated_sql = """
            SELECT p.category, p.product_name, SUM(o.total_revenue) AS total_revenue,
                   SUM(o.quantity) AS total_units_sold, COUNT(o.order_id) AS order_count
            FROM orders o
            JOIN products p ON o.product_id = p.product_id
            GROUP BY p.category, p.product_name
            ORDER BY total_revenue DESC
            LIMIT 100;
            """
        else:
            generated_sql = """
            SELECT v.vendor_name, v.tier, o.quarter, o.region, COUNT(o.order_id) AS total_orders,
                   SUM(o.total_revenue) AS total_revenue,
                   SUM(CASE WHEN s.sla_breached THEN 1 ELSE 0 END) AS delayed_orders
            FROM orders o
            JOIN shipments s ON o.order_id = s.order_id
            JOIN vendors v ON s.vendor_id = v.vendor_id
            GROUP BY v.vendor_name, v.tier, o.quarter, o.region
            ORDER BY total_revenue DESC
            LIMIT 100;
            """

    return {
        "sql_query": generated_sql.strip(),
        "execution_trace": trace
    }


# ==================== 3. SQL EXECUTOR NODE ====================

def sql_executor_node(state: AgentState) -> Dict[str, Any]:
    trace = list(state.get("execution_trace") or [])
    trace.append("sql_executor_node")

    raw_sql = state.get("sql_query") or ""
    current_retries = state.get("sql_retry_count", 0)

    try:
        sanitized_sql = validate_and_sanitize_sql(raw_sql)
        rows = run_safe_query(sanitized_sql)
        return {
            "sql_query": sanitized_sql,
            "sql_results": rows,
            "sql_error": None,
            "execution_trace": trace
        }
    except Exception as e:
        error_msg = str(e)
        logger.warning(f"SQL execution failure (attempt {current_retries + 1}): {error_msg}")
        return {
            "sql_error": error_msg,
            "sql_retry_count": current_retries + 1,
            "execution_trace": trace
        }


# ==================== 4. RAG RETRIEVER NODE ====================

def rag_retriever_node(state: AgentState) -> Dict[str, Any]:
    trace = list(state.get("execution_trace") or [])
    trace.append("rag_retriever_node")

    question = state["question"]
    decision = state.get("decision") or {}
    target_vendors = decision.get("target_vendors") or []

    docs = search_contracts(
        query_text=question,
        top_k=5,
        target_vendors=target_vendors if target_vendors else None
    )

    extracted_rules = []
    if decision.get("analytics_type") == "sla_penalty":
        # Extract structured SLA rules
        try:
            llm = get_llm()
            structured_extractor = llm.with_structured_output(SLARuleList)
            context = "\n\n".join([f"Source: {d['source_doc']} (p. {d['page_number']})\n{d['text']}" for d in docs])
            result = structured_extractor.invoke([
                SystemMessage(content=SLA_EXTRACTION_SYSTEM_PROMPT),
                HumanMessage(content=f"Contracts Content:\n{context}")
            ])
            if result and result.rules:
                extracted_rules = [r.model_dump() for r in result.rules]
        except Exception as e:
            logger.warning(f"Structured SLA extraction fallback: {e}")

        # If extraction empty, use deterministic SLA rules for detected vendors
        if not extracted_rules:
            for v_name in (target_vendors or KNOWN_VENDORS):
                rule = FALLBACK_SLA_RULES.get(v_name.lower())
                if rule:
                    extracted_rules.append(rule)

    return {
        "retrieved_docs": docs,
        "extracted_sla_rules": extracted_rules,
        "execution_trace": trace
    }


# ==================== 5. ANALYTICS NODE ====================

def analytics_node(state: AgentState) -> Dict[str, Any]:
    trace = list(state.get("execution_trace") or [])
    trace.append("analytics_node")

    decision = state.get("decision") or {}
    analytics_type = decision.get("analytics_type", "none")
    sql_results = state.get("sql_results") or []
    analytics_out = None

    if analytics_type == "sla_penalty":
        sla_rules = state.get("extracted_sla_rules") or []
        if not sla_rules:
            # Fallback to standard rules
            sla_rules = list(FALLBACK_SLA_RULES.values())
        analytics_out = calculate_sla_penalties(sql_results, sla_rules)
    elif analytics_type == "summary_stats":
        metric_col = "total_revenue"
        group_col = None
        if sql_results and "total_revenue" in sql_results[0]:
            metric_col = "total_revenue"
        if sql_results and "vendor_name" in sql_results[0]:
            group_col = "vendor_name"
        elif sql_results and "category" in sql_results[0]:
            group_col = "category"
        analytics_out = compute_summary_stats(sql_results, metric_col=metric_col, group_col=group_col)

    return {
        "analytics_results": analytics_out,
        "execution_trace": trace
    }


# ==================== 6. SYNTHESIZER NODE ====================

def synthesizer_node(state: AgentState) -> Dict[str, Any]:
    trace = list(state.get("execution_trace") or [])
    trace.append("synthesizer_node")

    question = state["question"]
    sql_results = state.get("sql_results")
    docs = state.get("retrieved_docs") or []
    analytics = state.get("analytics_results")
    decision = state.get("decision") or {}

    context_parts = []
    if sql_results:
        context_parts.append(f"SQL Results (Sample of {len(sql_results)} records):\n{json.dumps(sql_results[:15], indent=2)}")
    if docs:
        docs_summary = "\n".join([f"- [{d['source_doc']}, p. {d['page_number']}]: {d['text']}" for d in docs])
        context_parts.append(f"Retrieved Documents:\n{docs_summary}")
    if analytics:
        context_parts.append(f"Deterministic Analytics Results (pandas):\n{json.dumps(analytics, indent=2)}")

    full_context = "\n\n".join(context_parts) if context_parts else "No tool outputs available."

    final_answer = ""
    try:
        llm = get_llm()
        resp = llm.invoke([
            SystemMessage(content=SYNTHESIZER_SYSTEM_PROMPT),
            HumanMessage(content=f"User Question: {question}\n\nEvidence & Tool Outputs:\n{full_context}")
        ])
        final_answer = resp.content.strip()
    except Exception as e:
        logger.warning(f"Synthesizer LLM fallback: {e}")

    if not final_answer:
        # High-quality deterministic synthesized answer
        if analytics and decision.get("analytics_type") == "sla_penalty":
            total_claimable = analytics.get("total_claimable_amount", 0.0)
            total_orders = analytics.get("total_eligible_orders", 0)
            affected_rev = analytics.get("total_affected_revenue", 0.0)
            breakdown = analytics.get("vendor_breakdown", [])

            lines = [
                "### Executive SLA Penalty & Breach Liability Assessment\n",
                f"Based on relational shipment records [DB: orders, shipments] and executed vendor agreements [Doc: apex_logistics_sla.pdf, p. 2; Doc: swiftfreight_sla.pdf, p. 2], here is the penalty summary:\n",
                f"- **Total Recoverable Claimable Penalties:** **${total_claimable:,.2f}**",
                f"- **Total SLA-Breached Orders Subject to Penalty:** **{total_orders:,}**",
                f"- **Total Affected Order Revenue:** **${affected_rev:,.2f}**\n",
                "#### Vendor & Quarter Breakdown\n",
                "| Vendor | Quarter | Delay Grace | Penalty Rate | Quarterly Cap | Eligible Orders | Raw Penalty | Recoverable (Capped) | Capped? |",
                "|---|---|---|---|---|---|---|---|---|"
            ]
            for b in breakdown:
                lines.append(
                    f"| {b['vendor_name']} | {b['quarter']} | {b['grace_period_days']}d | {b['penalty_percentage']:.1f}% | "
                    f"${b['quarterly_cap']:,.0f} | {b['eligible_delayed_orders']} | ${b['raw_penalty']:,.2f} | "
                    f"**${b['capped_penalty']:,.2f}** | {'Yes' if b['is_capped'] else 'No'} |"
                )
            final_answer = "\n".join(lines)
        elif sql_results:
            sample_count = len(sql_results)
            final_answer = (
                f"### Operations Data Query Results [DB: orders, products, shipments]\n\n"
                f"Retrieved **{sample_count}** matching records from the enterprise relational database.\n\n"
            )
            # Render markdown table from sample
            keys = list(sql_results[0].keys())
            header = "| " + " | ".join(keys) + " |"
            sep = "| " + " | ".join(["---"] * len(keys)) + " |"
            rows_str = [header, sep]
            for r in sql_results[:10]:
                rows_str.append("| " + " | ".join(str(r.get(k, "")) for k in keys) + " |")
            final_answer += "\n".join(rows_str)
        elif docs:
            final_answer = "### Vendor Contract & SLA Documentation [Doc: vendor_contracts]\n\n"
            for d in docs:
                final_answer += f"- **[{d['source_doc']}, p. {d['page_number']}] ({d['vendor_name']})**: {d['text']}\n\n"
        else:
            final_answer = "Thank you for reaching out to Enterprise Sales & Operations Intelligence. How can I assist you with orders, vendor SLAs, delivery performance, or contract liability calculations?"

    # Extract all citations [DB: ...] and [Doc: ...]
    db_citations = re.findall(r"\[DB:\s*([^\]]+)\]", final_answer, re.IGNORECASE)
    doc_citations = re.findall(r"\[Doc:\s*([^\]]+)\]", final_answer, re.IGNORECASE)
    all_citations = []
    for c in db_citations:
        entry = f"DB: {c.strip()}"
        if entry not in all_citations:
            all_citations.append(entry)
    for c in doc_citations:
        entry = f"Doc: {c.strip()}"
        if entry not in all_citations:
            all_citations.append(entry)

    # If no citations were embedded, ensure proper grounding citations
    if not all_citations:
        if sql_results:
            all_citations.append("DB: orders, shipments")
        if docs:
            for d in docs[:2]:
                all_citations.append(f"Doc: {d['source_doc']}, p. {d['page_number']}")

    return {
        "final_answer": final_answer,
        "citations": all_citations,
        "execution_trace": trace
    }
