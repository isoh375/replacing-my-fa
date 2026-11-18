import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import auth
from api import main
from fa import store


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "STORE", store.MemoryStore())
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    return TestClient(main.app)


def answers(client) -> dict:
    a = client.get("/api/interview").json()["answers"]
    a.update(age=30, monthly_income=5_000, monthly_expenses=2_500, cash_savings=5_000,
             spend_mode="total", events=["home"], retire_age=62)
    return a


def test_pages_wait_for_the_questions(client):
    assert client.get("/api/me").json()["confirmed"] is False
    assert client.get("/api/overview").status_code == 409


def test_interview_preview_then_finish(client):
    a = answers(client)
    drafts = client.post("/api/interview/preview", json={"answers": a}).json()["goals"]
    kinds = [g["kind"] for g in drafts]
    assert kinds[0] == "emergency" and "home" in kinds and "retirement" in kinds
    assert all(g["why"] for g in drafts)

    done = client.post("/api/interview", json={"answers": a, "chosen": [0, 1, 2]}).json()
    assert done == {"first_time": True, "added": 3, "updated": 0}
    overview = client.get("/api/overview").json()
    assert len(overview["goals"]) == 3
    assert overview["todo"]
    assert client.get("/api/tracker").json()["snapshots"]   # first check-in recorded


def test_interview_needs_the_required_answers(client):
    a = answers(client)
    a["monthly_income"] = None
    r = client.post("/api/interview/preview", json={"answers": a})
    assert r.status_code == 422 and "salary" in r.json()["detail"]


def test_profile_changes_are_validated(client):
    client.post("/api/sample")
    assert client.put("/api/profile", json={"salary": 1}).status_code == 422
    assert client.put("/api/profile", json={"cash_savings": -5}).status_code == 422
    assert client.put("/api/profile", json={"age": 12}).status_code == 422
    p = client.put("/api/profile", json={"cash_savings": 50_000}).json()
    assert p["cash_savings"] == 50_000 and p["derived"]["net_worth"] > 0


def test_goals_can_be_added_changed_and_removed(client):
    client.post("/api/sample")
    kinds = {k["kind"]: k for k in client.get("/api/goal-kinds").json()}
    assert not kinds["retirement"]["available"]
    assert client.post("/api/goals", json={"kind": "retirement"}).status_code == 409

    goals = client.post("/api/goals", json={"kind": "purchase"}).json()["goals"]
    car = goals[-1]
    goals = client.put(f"/api/goals/{car['id']}", json={"name": "Car", "target": 30_000,
                                                         "monthly": 300}).json()["goals"]
    car = next(g for g in goals if g["id"] == car["id"])
    assert (car["name"], car["target"], car["monthly"]) == ("Car", 30_000, 300)
    goals = client.delete(f"/api/goals/{car['id']}").json()["goals"]
    assert car["id"] not in {g["id"] for g in goals}


def test_spending_and_what_if(client):
    client.post("/api/sample")
    s = client.get("/api/spending").json()
    assert s["breakdown"]["needs"] + s["breakdown"]["wants"] == s["breakdown"]["total"]
    w = client.post("/api/spending/what-if", json={"cuts": {"dining": 200, "housing": 100,
                                                            "travel": 99_999}}).json()
    assert w["freed"] == 400          # housing is a need and travel is capped at what's spent
    assert w["chance"] >= w["chance_now"]
    s = client.put("/api/spending", json={"amounts": {"groceries": 500, "dining": 300}}).json()
    assert s["monthly_expenses"] == 800


def test_check_in_records_a_month(client):
    client.post("/api/sample")
    before = len(client.get("/api/tracker").json()["snapshots"])
    t = client.post("/api/checkins", json={
        "when": "2026-01-15", "cash_savings": 1, "investments": 2, "debts": 0,
        "cpf_oa": 3, "cpf_sa": 4, "cpf_ma": 5}).json()
    assert len(t["snapshots"]) == before + 1
    assert client.post("/api/checkins", json={
        "when": "2999-01-01", "cash_savings": 1, "investments": 2, "debts": 0,
        "cpf_oa": 3, "cpf_sa": 4, "cpf_ma": 5}).status_code == 422


def test_the_working_pages(client):
    client.post("/api/sample")
    assert client.get("/api/cpf").json()["projection"][0]["age"] == 28
    assert len(client.get("/api/protection").json()["gaps"]) == 3
    inv = client.get("/api/investing").json()
    assert len(inv["fan"]["p50"]) == inv["years"] + 1
    assert any(s["name"].startswith("Build-To-Order") for s in client.get("/api/schemes").json())


def test_export_import_and_delete(client):
    client.post("/api/sample")
    saved = client.get("/api/export").json()
    client.delete("/api/me")
    assert client.get("/api/me").json()["confirmed"] is False
    assert client.post("/api/import", json=saved).json() == {"ok": True}
    assert client.get("/api/export").json()["goals"] == saved["goals"]
    assert client.post("/api/import", json={"profile": {"age": "x"}, "goals": [{"oops": 1}]}
                       ).status_code == 422


def test_sign_in_keeps_users_apart(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")

    def fake_verify(token):
        if token not in ("alice", "bob"):
            raise HTTPException(401, "bad token")
        return {"sub": token, "iss": "accounts.google.com"}

    monkeypatch.setattr(auth, "verify", fake_verify)
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer mallory"}).status_code == 401

    alice = {"Authorization": "Bearer alice"}
    bob = {"Authorization": "Bearer bob"}
    client.post("/api/sample", headers=alice)
    assert client.get("/api/me", headers=alice).json() == {
        "user": "google:alice", "confirmed": True, "has_goals": True}
    assert client.get("/api/me", headers=bob).json()["confirmed"] is False
    assert client.get("/api/config").json()["google_client_id"] == "test-client"


def test_web_app_and_docs_are_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/api/overview").headers["cache-control"] == "no-store"
