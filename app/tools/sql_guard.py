import re
import sqlglot
from sqlglot import exp


class SQLValidationError(Exception):
    """Raised when an LLM-generated SQL query violates read-only or structural constraints."""
    pass


# Collect all forbidden mutating AST expression classes safely
FORBIDDEN_EXPRESSION_NAMES = [
    "Insert", "Update", "Delete", "Drop", "Alter", "Create",
    "TruncateTable", "Grant", "Revoke", "Command", "Commit",
    "Rollback", "Set", "Merge"
]
FORBIDDEN_EXPRESSIONS = tuple(
    getattr(exp, name) for name in FORBIDDEN_EXPRESSION_NAMES if hasattr(exp, name)
)


def validate_and_sanitize_sql(raw_sql: str) -> str:
    """
    Validates that the provided SQL query:
    1. Is a single SELECT or UNION of SELECTs statement.
    2. Contains no mutating or administrative commands (DROP, DELETE, UPDATE, INSERT, ALTER, TRUNCATE, etc.).
    3. Blocks stacked / multi-statement injections (e.g., SELECT 1; DROP TABLE orders;).
    4. Automatically enforces a LIMIT 100 if the outer SELECT lacks LIMIT (unless it is a pure aggregate query without GROUP BY).
    """
    if not raw_sql or not raw_sql.strip():
        raise SQLValidationError("SQL query is empty.")

    # 1. Strip markdown code fences (```sql ... ``` or ``` ...) and trailing semicolons
    cleaned = raw_sql.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = cleaned.strip()

    # Remove all trailing semicolons and whitespace
    cleaned = re.sub(r";+\s*$", "", cleaned).strip()

    if not cleaned:
        raise SQLValidationError("SQL query contains no executable statement.")

    # 2. Parse via sqlglot
    try:
        expressions = sqlglot.parse(cleaned, read="postgres")
    except Exception as e:
        raise SQLValidationError(f"Failed to parse SQL query with sqlglot: {str(e)}")

    if not expressions:
        raise SQLValidationError("No valid SQL expressions parsed.")

    # Block stacked queries
    if len(expressions) != 1:
        raise SQLValidationError(
            f"Multiple SQL statements detected ({len(expressions)}). Only a single SELECT statement is allowed."
        )

    expression = expressions[0]
    if expression is None:
        raise SQLValidationError("Parsed SQL expression is None.")

    # 3. Check root AST node type
    if not isinstance(expression, (exp.Select, exp.Union)):
        raise SQLValidationError(
            f"Invalid root statement '{type(expression).__name__}'. Only SELECT or UNION queries are permitted."
        )

    # 4. Walk AST to detect any forbidden mutating nodes
    for node in expression.walk():
        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            raise SQLValidationError(
                f"Forbidden SQL operation detected: {type(node).__name__}. Only read-only operations are permitted."
            )

    # 5. Check LIMIT clause
    # Check if query is a pure scalar aggregate without GROUP BY
    has_agg = bool(expression.find(exp.AggFunc))
    has_group = bool(expression.find(exp.Group))
    is_pure_scalar_agg = has_agg and not has_group

    if isinstance(expression, exp.Select):
        if not expression.args.get("limit") and not is_pure_scalar_agg:
            expression = expression.limit(100)
    elif isinstance(expression, exp.Union):
        if not expression.args.get("limit") and not is_pure_scalar_agg:
            expression = expression.limit(100)

    # Return dialect-safe SQL string
    return expression.sql(dialect="postgres")
