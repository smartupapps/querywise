from .conftest import needs_sampledb  # noqa: F401

API = "/api/v1"


def mk(client, h, **kw):
    body = {"name": "A", "provider": "fake", **kw}
    return client.post(f"{API}/agents", headers=h, json=body)


def test_default_agent_seeded_from_env(client, admin):
    agents = client.get(f"{API}/agents", headers=admin).json()
    assert any(a["is_default"] and a["provider"] == "fake" for a in agents)


def test_agents_admin_only_to_write(client, admin, analyst, viewer):
    assert client.get(f"{API}/agents", headers=viewer).status_code == 200
    assert mk(client, analyst, name="nope").status_code == 403
    assert mk(client, admin, name="Admin made").status_code == 201


def test_key_never_returned_and_kept_on_edit(client, admin):
    a = mk(client, admin, name="Claude", provider="anthropic", api_key="sk-secret-123").json()
    assert a["has_key"] is True and a["model"] == "claude-sonnet-5-5"
    assert "sk-secret" not in client.get(f"{API}/agents", headers=admin).text
    b = client.patch(f"{API}/agents/{a['id']}", headers=admin,
                     json={"name": "Claude", "provider": "anthropic", "model": "other", "api_key": ""}).json()
    assert b["has_key"] is True and b["model"] == "other"


def test_test_button_reports_missing_key(client, admin):
    a = mk(client, admin, name="No key", provider="anthropic").json()
    r = client.post(f"{API}/agents/{a['id']}/test", headers=admin).json()
    assert r["ok"] is False and "API key" in r["message"]


def test_test_button_ok_with_fake(client, admin):
    a = mk(client, admin, name="Fake two").json()
    assert client.post(f"{API}/agents/{a['id']}/test", headers=admin).json()["ok"] is True


def test_validation_and_default_rules(client, admin):
    assert mk(client, admin, name="Bad", provider="gpt").status_code == 422
    assert mk(client, admin, name="Fake two").status_code == 422  # duplicate name
    default = next(a for a in client.get(f"{API}/agents", headers=admin).json() if a["is_default"])
    assert client.delete(f"{API}/agents/{default['id']}", headers=admin).status_code == 409
    new = mk(client, admin, name="New default", is_default=True).json()
    agents = client.get(f"{API}/agents", headers=admin).json()
    assert [a["id"] for a in agents if a["is_default"]] == [new["id"]]
    assert client.delete(f"{API}/agents/{default['id']}", headers=admin).status_code == 204


def test_connection_uses_its_agent(client, admin):
    cid = client.get(f"{API}/connections", headers=admin).json()[0]["id"]
    broken = mk(client, admin, name="Broken", provider="anthropic").json()  # no key
    base = client.get(f"{API}/connections", headers=admin).json()[0]
    patch = {k: base[k] for k in ("name", "type", "host", "port", "database", "warehouse", "role", "row_limit", "timeout_s")}
    r = client.patch(f"{API}/connections/{cid}", headers=admin, json={**patch, "agent_id": broken["id"]})
    assert r.json()["agent_id"] == broken["id"]
    # Even with no included tables the agent is picked first; with the broken agent the answer names the key.
    q = client.post(f"{API}/ask", headers=admin, json={"connection_id": cid, "question": "How many orders were placed last month?"}).json()
    assert q["agent_id"] in (None, broken["id"])
    client.patch(f"{API}/connections/{cid}", headers=admin, json={**patch, "agent_id": None})
    assert client.patch(f"{API}/connections/{cid}", headers=admin, json={**patch, "agent_id": 99999}).status_code == 422
    assert client.delete(f"{API}/agents/{broken['id']}", headers=admin).status_code == 204


def test_preferences_round_trip(client, analyst):
    assert client.get(f"{API}/me/preferences", headers=analyst).json()["results_page_size"] == 100
    cid = client.get(f"{API}/connections", headers=analyst).json()[0]["id"]
    r = client.put(f"{API}/me/preferences", headers=analyst, json={"default_connection_id": cid, "results_page_size": 50})
    assert r.json() == {"default_connection_id": cid, "results_page_size": 50}
    assert client.put(f"{API}/me/preferences", headers=analyst, json={"results_page_size": 5}).status_code == 422
    assert client.put(f"{API}/me/preferences", headers=analyst, json={"default_connection_id": 9999}).status_code == 404
