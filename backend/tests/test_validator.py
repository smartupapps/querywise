import pytest

from app.agent.validator import SchemaColumnInfo, SchemaTableInfo, validate


def table(name, *cols, included=True, sensitive=()):
    return SchemaTableInfo("shop", name, included,
                           {c.lower(): SchemaColumnInfo(c, sensitive=c in sensitive) for c in cols})


SCHEMA = [
    table("customers", "customer_id", "full_name", "email", "city", sensitive=("email",)),
    table("orders", "order_id", "customer_id", "status", "order_date"),
    table("employee_salaries", "monthly_salary", included=False),
]
DIALECTS = ["postgres", "snowflake", "oracle"]


@pytest.mark.parametrize("dialect", DIALECTS)
def test_valid_join_gets_row_limit(dialect):
    v = validate("select c.city, count(*) n from shop.customers c join shop.orders o "
                 "on o.customer_id = c.customer_id group by c.city order by n desc", dialect, SCHEMA, 1000)
    assert v.ok, v.message
    assert ("FETCH FIRST 1000 ROWS ONLY" if dialect == "oracle" else "LIMIT 1000") in v.sql
    assert v.tables == ["shop.customers", "shop.orders"]


def test_high_limit_is_lowered():
    v = validate("select order_id from shop.orders limit 99999", "postgres", SCHEMA, 1000)
    assert v.ok and "LIMIT 1000" in v.sql


@pytest.mark.parametrize("sql", [
    "delete from shop.orders where status = 'cancelled'",
    "update shop.orders set status = 'x'",
    "drop table shop.orders",
    "select 1; select 2",
    "select * into backup from shop.orders",
    "select order_id from shop.orders for update",
    "insert into shop.orders values (1)",
])
def test_not_read_only(sql):
    v = validate(sql, "postgres", SCHEMA, 1000)
    assert not v.ok and v.code == "not_read_only"


@pytest.mark.parametrize("sql", ["select pg_sleep(10)", "select dbms_lock.sleep(5) from dual",
                                 "select system$cancel_all_queries(1)"])
def test_function_blocklist(sql):
    assert validate(sql, "postgres", SCHEMA, 1000).code == "blocked_function"


def test_excluded_table_refused():
    v = validate("select avg(monthly_salary) from shop.employee_salaries", "postgres", SCHEMA, 1000)
    assert v.code == "excluded" and "employee_salaries" in v.message


def test_unknown_column_and_table():
    assert validate("select bogus from shop.orders", "postgres", SCHEMA, 1000).code == "unknown_object"
    assert validate("select 1 from shop.nope", "postgres", SCHEMA, 1000).code == "unknown_object"
    assert validate("select o.bogus from shop.orders o", "postgres", SCHEMA, 1000).retryable


def test_sensitive_column_blocked_in_select_filter_and_star():
    for sql in ["select email from shop.customers",
                "select customer_id from shop.customers where email like '%@x.com'",
                "select * from shop.customers",
                "select c.* from shop.customers c"]:
        v = validate(sql, "postgres", SCHEMA, 1000)
        assert v.code == "sensitive", sql
    assert "email" in validate("select email from shop.customers", "postgres", SCHEMA, 1000).message


def test_count_star_and_aliases_allowed():
    v = validate("select status, count(*) as n from shop.orders group by status order by n", "postgres", SCHEMA, 1000)
    assert v.ok, v.message


def test_parse_error_is_retryable():
    v = validate("select from where", "postgres", SCHEMA, 1000)
    assert v.code == "parse" and v.retryable
