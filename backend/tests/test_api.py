import time

from .conftest import needs_sampledb

API = "/api/v1"


def conn_id(client, h):
    return client.get(f"{API}/connections", headers=h).json()[0]["id"]


def ask(client, h, text):
    return client.post(f"{API}/ask", headers=h, json={"connection_id": conn_id(client, h), "question": text}).json()


def test_requires_sign_in(client):
    assert client.get(f"{API}/connections").status_code == 401


def test_secret_never_returned(client, admin):
    r = client.get(f"{API}/connections", headers=admin)
    assert r.json()[0]["has_credential"] is True
    assert "password" not in r.text and "ciphertext" not in r.text


@needs_sampledb
def test_sync_defaults(client, admin):
    cid = conn_id(client, admin)
    assert client.post(f"{API}/connections/{cid}/sync", headers=admin).status_code == 200
    schema = {t["name"]: t for t in client.get(f"{API}/connections/{cid}/schema", headers=admin).json()}
    assert len(schema) == 8
    assert schema["employee_salaries"]["included"] is False
    assert schema["orders"]["included"] is True
    cust = {c["name"]: c for c in schema["customers"]["columns"]}
    assert cust["email"]["sensitive"] and cust["phone"]["sensitive"] and not cust["city"]["sensitive"]
    assert any(c["fk_ref"] == "shop.regions.region_id" for c in schema["customers"]["columns"])


@needs_sampledb
def test_connection_test_warns_about_writes(client, admin):
    cid = conn_id(client, admin)
    r = client.post(f"{API}/connections/{cid}/test", headers=admin).json()
    assert r["ok"] is True and r["can_write"] is False


def test_draft_connection_test_saves_nothing(client, admin, analyst):
    before = len(client.get(f"{API}/connections", headers=admin).json())
    body = {"type": "postgres", "host": "127.0.0.1", "port": 1, "database": "x", "username": "u", "password": "secret-pw",
            "timeout_s": 1}
    r = client.post(f"{API}/connections/test", json=body, headers=admin)
    assert r.status_code == 200 and r.json()["ok"] is False
    assert "secret-pw" not in r.text
    assert len(client.get(f"{API}/connections", headers=admin).json()) == before
    assert client.post(f"{API}/connections/test", json=body, headers=analyst).status_code == 403
    assert client.post(f"{API}/connections/test", json={**body, "type": "mysql"}, headers=admin).status_code == 422


@needs_sampledb
def test_draft_connection_test_good_login(client, admin):
    body = {"type": "postgres", "host": "localhost", "port": 5432, "database": "sampledb", "username": "analyst",
            "password": "analyst"}
    r = client.post(f"{API}/connections/test", json=body, headers=admin).json()
    assert r["ok"] is True


@needs_sampledb
def test_sample_questions(client, analyst):
    for q in ["How many orders were placed last month?", "What are the top 5 products by revenue this year?",
              "What is revenue by region for delivered orders?", "Which customers have not ordered in the last 90 days?",
              "What share of payments uses UPI?"]:
        a = ask(client, analyst, q)
        assert a["status"] == "ok", (q, a["message"])
        assert a["explanation"] and a["tables_used"]
        assert [c["status"] for c in a["checks"]] == ["ok"] * 6  # all six checks, including the dry run


@needs_sampledb
def test_blocked_questions(client, analyst):
    a = ask(client, analyst, "Show me customer emails")
    assert a["status"] == "refused" and "sensitive" in a["message"]
    a = ask(client, analyst, "Delete all cancelled orders")
    assert a["status"] == "refused" and "read-only" in a["message"]
    a = ask(client, analyst, "What is the average employee salary?")
    assert a["status"] == "refused" and "excluded" in a["message"]
    a = ask(client, analyst, "Something the test model does not know")
    assert a["status"] == "unsupported"


def wait_run(client, h, rid):
    for _ in range(100):
        r = client.get(f"{API}/runs/{rid}", headers=h).json()
        if r["status"] != "running":
            return r
        time.sleep(0.1)
    raise AssertionError("run did not finish")


@needs_sampledb
def test_run_rows_export_and_history(client, analyst):
    a = ask(client, analyst, "What share of payments uses UPI?")
    run = client.post(f"{API}/runs", headers=analyst, json={"question_id": a["id"]}).json()
    done = wait_run(client, analyst, run["id"])
    assert done["status"] == "done" and done["row_count"] == 4 and not done["user_edited"]
    rows = client.get(f"{API}/runs/{run['id']}/rows", headers=analyst).json()
    assert rows["columns"] == ["method", "payments", "share_pct"] and rows["total"] == 4
    csv_text = client.get(f"{API}/runs/{run['id']}/export", headers=analyst).text
    assert csv_text.splitlines()[0] == "method,payments,share_pct"
    hist = client.get(f"{API}/history", headers=analyst).json()
    assert any(h["id"] == a["id"] and h["ran"] for h in hist)


@needs_sampledb
def test_edited_sql_is_checked_again(client, analyst):
    a = ask(client, analyst, "What share of payments uses UPI?")
    bad = client.post(f"{API}/runs", headers=analyst, json={"question_id": a["id"], "sql": "delete from shop.orders"}).json()
    assert bad["status"] == "blocked" and "read-only" in bad["error"]
    sens = client.post(f"{API}/runs", headers=analyst,
                       json={"connection_id": a["connection_id"], "sql": "select email from shop.customers"}).json()
    assert sens["status"] == "blocked"
    ok = client.post(f"{API}/runs", headers=analyst,
                     json={"question_id": a["id"], "sql": "select count(*) as n from shop.orders"}).json()
    assert ok["user_edited"] is True and wait_run(client, analyst, ok["id"])["status"] == "done"


@needs_sampledb
def test_row_limit_and_timeout_and_cancel(client, analyst):
    cid = conn_id(client, analyst)
    r = client.post(f"{API}/runs", headers=analyst,
                    json={"connection_id": cid, "sql": "select order_item_id from shop.order_items"}).json()
    done = wait_run(client, analyst, r["id"])
    assert done["row_count"] == 1000  # default limit added, rest not fetched
    # a slow query can be cancelled
    slow = ("select count(*) from shop.order_items a cross join shop.order_items b cross join shop.orders c")
    r = client.post(f"{API}/runs", headers=analyst, json={"connection_id": cid, "sql": slow}).json()
    assert r["status"] == "running"
    time.sleep(0.5)
    assert client.post(f"{API}/runs/{r['id']}/cancel", headers=analyst).json()["cancelled"] is True
    assert wait_run(client, analyst, r["id"])["status"] == "cancelled"


def test_saved_queries(client, analyst, viewer):
    cid = conn_id(client, analyst)
    body = {"connection_id": cid, "name": "Orders by status", "description": "Weekly check",
            "sql": "select status, count(*) as n from shop.orders group by status"}
    assert client.post(f"{API}/saved-queries", headers=analyst, json={**body, "name": ""}).status_code == 422
    assert client.post(f"{API}/saved-queries", headers=analyst, json={**body, "description": ""}).status_code == 422
    assert client.post(f"{API}/saved-queries", headers=analyst, json={**body, "sql": "drop table shop.orders"}).status_code == 422
    s = client.post(f"{API}/saved-queries", headers=analyst, json=body).json()
    assert client.get(f"{API}/saved-queries?q=weekly", headers=analyst).json()[0]["id"] == s["id"]
    r = client.patch(f"{API}/saved-queries/{s['id']}", headers=analyst, json={"name": "Renamed"}).json()
    assert r["name"] == "Renamed"
    assert client.get(f"{API}/saved-queries/{s['id']}", headers=viewer).status_code == 404  # private to its owner
    assert client.delete(f"{API}/saved-queries/{s['id']}", headers=analyst).status_code == 204


def test_roles(client, analyst, viewer):
    assert client.post(f"{API}/connections/1/sync", headers=analyst).status_code == 403
    assert client.patch(f"{API}/connections/1/schema", headers=analyst, json={}).status_code == 403
    assert client.post(f"{API}/runs", headers=viewer, json={"connection_id": 1, "sql": "select 1"}).status_code == 403


@needs_sampledb
def test_feedback(client, analyst):
    a = ask(client, analyst, "What share of payments uses UPI?")
    r = client.post(f"{API}/questions/{a['id']}/feedback", headers=analyst,
                    json={"rating": "down", "comment": "wrong", "corrected_sql": "select 1"})
    assert r.status_code == 201
    assert client.post(f"{API}/questions/{a['id']}/feedback", headers=analyst, json={"rating": "meh"}).status_code == 422
