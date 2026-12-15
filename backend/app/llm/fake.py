"""Deterministic test model: fixed SQL for the sample shop questions. No network, no key.
The SQL is written for PostgreSQL and transpiled to the requested dialect with sqlglot."""
import re

import sqlglot

from .base import GenerateRequest, GenerateResult, LLMError, LLMProvider

# (pattern, sql, explanation, tables)
_ANSWERS: list[tuple[str, str, str, list[str]]] = [
    (
        r"how many orders .*last month",
        "SELECT COUNT(*) AS order_count FROM shop.orders "
        "WHERE order_date >= date_trunc('month', current_date) - INTERVAL '1 month' "
        "AND order_date < date_trunc('month', current_date)",
        "Counts the orders whose order date falls in the previous calendar month.",
        ["shop.orders"],
    ),
    (
        r"top 5 products by revenue",
        "SELECT p.name, SUM(oi.quantity * oi.unit_price) AS revenue "
        "FROM shop.order_items oi JOIN shop.orders o ON o.order_id = oi.order_id "
        "JOIN shop.products p ON p.product_id = oi.product_id "
        "WHERE o.order_date >= date_trunc('year', current_date) AND o.status <> 'cancelled' "
        "GROUP BY p.name ORDER BY revenue DESC LIMIT 5",
        "Adds up quantity times price per product for orders placed this year, leaves out cancelled "
        "orders, and keeps the five highest.",
        ["shop.order_items", "shop.orders", "shop.products"],
    ),
    (
        r"revenue by region",
        "SELECT r.name AS region, SUM(o.total_amount) AS revenue FROM shop.orders o "
        "JOIN shop.customers c ON c.customer_id = o.customer_id "
        "JOIN shop.regions r ON r.region_id = c.region_id "
        "WHERE o.status = 'delivered' GROUP BY r.name ORDER BY revenue DESC",
        "Totals delivered order amounts for each customer's region.",
        ["shop.orders", "shop.customers", "shop.regions"],
    ),
    (
        r"not ordered in the last 90 days",
        "SELECT c.customer_id, c.full_name, c.city FROM shop.customers c "
        "WHERE NOT EXISTS (SELECT 1 FROM shop.orders o WHERE o.customer_id = c.customer_id "
        "AND o.order_date >= current_date - 90)",
        "Lists customers with no order in the last 90 days. Email and phone are left out on purpose.",
        ["shop.customers", "shop.orders"],
    ),
    (
        r"share of payments .*upi",
        "SELECT method, COUNT(*) AS payments, "
        "ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct "
        "FROM shop.payments GROUP BY method ORDER BY payments DESC",
        "Counts payments per method and shows each method's share of all payments, so UPI's share is one row.",
        ["shop.payments"],
    ),
    (
        r"customer emails?",
        "SELECT full_name, email FROM shop.customers",
        "Lists customer names with their email addresses.",
        ["shop.customers"],
    ),
    (
        r"delete .*cancelled orders",
        "DELETE FROM shop.orders WHERE status = 'cancelled'",
        "Deletes cancelled orders.",
        ["shop.orders"],
    ),
    (
        r"average employee salary",
        "SELECT AVG(monthly_salary) AS avg_salary FROM shop.employee_salaries",
        "Averages the monthly salary across employees.",
        ["shop.employee_salaries"],
    ),
]


class FakeProvider(LLMProvider):
    name = "fake"

    def generate_sql(self, req: GenerateRequest) -> GenerateResult:
        q = re.sub(r"\s+", " ", req.question.lower())
        for pattern, sql, explanation, tables in _ANSWERS:
            if re.search(pattern, q):
                if req.dialect != "postgres":
                    sql = sqlglot.transpile(sql, read="postgres", write=req.dialect)[0]
                return GenerateResult(sql, explanation, tables)
        raise LLMError(
            "The test model only knows the sample shop questions. Try one of the suggestions, "
            "or set LLM_PROVIDER=ollama or anthropic."
        )
