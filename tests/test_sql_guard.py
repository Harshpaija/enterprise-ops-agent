import pytest
from app.tools.sql_guard import validate_and_sanitize_sql, SQLValidationError


def test_valid_select_query():
    sql = "SELECT order_id, total_revenue FROM orders WHERE quarter = 'Q1'"
    result = validate_and_sanitize_sql(sql)
    assert "LIMIT 100" in result
    assert "FROM orders" in result.lower() or "from orders" in result.lower()


def test_valid_select_with_existing_limit():
    sql = "SELECT * FROM products LIMIT 10"
    result = validate_and_sanitize_sql(sql)
    assert "LIMIT 10" in result
    assert "LIMIT 100" not in result


def test_pure_aggregate_no_group_by():
    sql = "SELECT COUNT(*), SUM(total_revenue) FROM orders"
    result = validate_and_sanitize_sql(sql)
    # Pure aggregate does not require forced LIMIT 100
    assert "COUNT(*)" in result


def test_aggregate_with_group_by_gets_limit():
    sql = "SELECT region, SUM(total_revenue) FROM orders GROUP BY region"
    result = validate_and_sanitize_sql(sql)
    assert "LIMIT 100" in result


def test_markdown_code_fences_stripped():
    raw = "```sql\nSELECT * FROM vendors;\n```"
    result = validate_and_sanitize_sql(raw)
    assert "```" not in result
    assert "FROM vendors" in result


def test_block_stacked_injection():
    sql = "SELECT 1; DROP TABLE orders;"
    with pytest.raises(SQLValidationError) as exc:
        validate_and_sanitize_sql(sql)
    assert "Multiple SQL statements" in str(exc.value)


def test_block_drop_table():
    sql = "DROP TABLE shipments"
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql(sql)


def test_block_delete_mutation():
    sql = "DELETE FROM orders WHERE order_id = 1"
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql(sql)


def test_block_update_mutation():
    sql = "UPDATE products SET unit_price = 0.0 WHERE product_id = 1"
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql(sql)


def test_block_insert_mutation():
    sql = "INSERT INTO vendors (vendor_name) VALUES ('Hacker LLC')"
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql(sql)


def test_block_truncate_mutation():
    sql = "TRUNCATE TABLE shipments"
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql(sql)


def test_block_subquery_mutation_tricks():
    # If someone tries to nest mutating expressions in CTE or subquery
    sql = "SELECT * FROM (DELETE FROM orders RETURNING *) sub"
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql(sql)


def test_empty_query_rejected():
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql("")
    with pytest.raises(SQLValidationError):
        validate_and_sanitize_sql("   ")
