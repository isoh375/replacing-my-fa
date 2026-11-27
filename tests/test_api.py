import json

import pytest
from fastapi.testclient import TestClient

from api import main
from fa import accounts, advisor, explain, store


@pytest.fixture
def client(monkeypatch):
    real = main.app.state.store
    main.app.state.store = store.MemoryStore()
    monkeypatch.delenv("FA_ACCOUNTS", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(accounts, "_throttle", accounts._Throttle())
    yield TestClient(main.app)
    main.app.state.store = real


def answers(client) -> dict:
    a = client.get("/api/interview").json()["answers"]
    a.update(age=30, life_stage="settling", monthly_income=5_000, monthly_expenses=2_500, cash_savings=5_000,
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


def test_accounts_keep_users_apart(client, monkeypatch):
    assert client.post("/api/signup", json={"email": "a@x.sg", "password": "longenough"}
                       ).status_code == 404            # accounts are off by default
    monkeypatch.setenv("FA_ACCOUNTS", "1")
    assert client.get("/api/config").json()["accounts"] is True
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer made-up"}).status_code == 401

    alice = client.post("/api/signup", json={"email": "Alice@Example.com ", "password": "correct horse"})
    assert alice.status_code == 200 and alice.json()["email"] == "alice@example.com"
    bob = client.post("/api/signup", json={"email": "bob@example.com", "password": "battery staple"})
    as_alice = {"Authorization": "Bearer " + alice.json()["token"]}
    as_bob = {"Authorization": "Bearer " + bob.json()["token"]}

    client.post("/api/sample", headers=as_alice)
    me = client.get("/api/me", headers=as_alice).json()
    assert me["email"] == "alice@example.com" and me["confirmed"] is True
    assert client.get("/api/me", headers=as_bob).json()["confirmed"] is False

    # signing in again gives a second session; signing out ends only that one
    again = client.post("/api/signin", json={"email": "alice@example.com", "password": "correct horse"})
    second = {"Authorization": "Bearer " + again.json()["token"]}
    client.post("/api/signout", headers=second)
    assert client.get("/api/me", headers=second).status_code == 401
    assert client.get("/api/me", headers=as_alice).status_code == 200

    wrong = client.post("/api/signin", json={"email": "alice@example.com", "password": "nope nope"})
    assert wrong.status_code == 401 and "don't match" in wrong.json()["detail"]
    taken = client.post("/api/signup", json={"email": "ALICE@example.com", "password": "another one"})
    assert taken.status_code == 422


def test_deleting_an_account_removes_everything(client, monkeypatch):
    monkeypatch.setenv("FA_ACCOUNTS", "1")
    s = client.post("/api/signup", json={"email": "c@example.com", "password": "longenough"}).json()
    h = {"Authorization": "Bearer " + s["token"]}
    client.post("/api/sample", headers=h)
    assert client.delete("/api/me", headers=h).json() == {"ok": True}
    assert client.get("/api/me", headers=h).status_code == 401
    assert client.post("/api/signin", json={"email": "c@example.com", "password": "longenough"}
                       ).status_code == 401


def test_chat_is_off_without_a_key(client):
    chat = client.get("/api/chat").json()            # open before setup: it's one way to set up
    assert chat["enabled"] is False and chat["setting_up"] is True and chat["messages"] == []
    assert client.get("/api/config").json()["ai"] is False
    assert client.post("/api/chat", json={"message": "Hi"}).status_code == 503


def chat_lines(r) -> list[dict]:
    return [json.loads(line) for line in r.text.splitlines() if line]


def test_setting_up_through_the_chat(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(explain, "allowance", explain._Allowance())
    seen = {}

    def fake_respond(state, text, today):
        seen["text"] = text
        prop = advisor.propose(state, {
            "summary": "Set up your plan",
            "profile": {"age": 30, "life_stage": "starting", "monthly_income": 5_000,
                        "monthly_expenses": 2_500, "cash_savings": 5_000},
            "add_goals": [{"kind": "emergency"}, {"kind": "retirement"}], "finish_setup": True},
            today)
        chat = advisor.chat_of(state)
        chat["messages"] += [{"role": "user", "content": text},
                             {"role": "assistant", "content": "Here's your plan.", "proposal": prop}]
        yield {"type": "text", "text": "Here's your plan."}
        yield {"type": "proposal", "proposal": advisor.public(prop)}

    monkeypatch.setattr(advisor, "respond", fake_respond)
    r = client.post("/api/chat", json={"message": "  I'm 30 and just started work.  "})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    events = chat_lines(r)
    assert [e["type"] for e in events] == ["text", "proposal"] and seen["text"] == "I'm 30 and just started work."
    pid = events[1]["proposal"]["id"]

    chat = client.get("/api/chat").json()            # the conversation was saved
    assert chat["messages"][-1]["proposal"]["status"] == "pending"
    assert client.get("/api/overview").status_code == 409     # nothing saved before Accept

    done = client.post(f"/api/chat/proposals/{pid}/accept").json()
    assert done["proposal"]["status"] == "accepted" and done["setting_up"] is False and done["can_undo"]
    assert client.get("/api/me").json()["confirmed"] is True
    assert [g["kind"] for g in client.get("/api/overview").json()["goals"]] == ["emergency", "retirement"]
    assert client.post(f"/api/chat/proposals/{pid}/accept").status_code == 409

    undone = client.post("/api/chat/undo").json()
    assert undone["setting_up"] is True and not undone["can_undo"]
    assert client.post("/api/chat/undo").status_code == 409

    cleared = client.delete("/api/chat").json()
    assert cleared["messages"] == []


def test_chat_limits(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("FA_AI_DAILY_LIMIT", "1")
    monkeypatch.setattr(explain, "allowance", explain._Allowance())
    monkeypatch.setattr(advisor, "respond", lambda state, text, today: iter([{"type": "text", "text": "Hi"}]))
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422
    assert client.post("/api/chat", json={"message": "x" * 5_000}).status_code == 422
    assert client.post("/api/chat", json={"message": "Hello"}).status_code == 200
    assert client.post("/api/chat", json={"message": "Again"}).status_code == 429
    assert client.post("/api/chat/proposals/nope/decline").status_code == 409


def test_web_app_and_docs_are_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/api/overview").headers["cache-control"] == "no-store"


def test_take_home_salary_and_life_stage_on_the_profile(client):
    client.post("/api/sample")
    setup = client.get("/api/interview").json()
    assert setup["answers"]["life_stage"] == "settling"
    assert {s["key"] for s in setup["stages"]} >= {"starting", "nearing"}

    p = client.put("/api/profile", json={"salary_basis": "net", "monthly_income": 4_000}).json()
    assert p["monthly_income"] == 5_000 and p["derived"]["take_home"] == 4_000
    assert client.put("/api/profile", json={"life_stage": "retired-ish"}).status_code == 422
    assert client.put("/api/profile", json={"salary_basis": "weekly"}).status_code == 422
    p = client.put("/api/profile", json={"life_stage": "family"}).json()
    assert p["derived"]["stage"]["label"] == "Raising a family"
    titles = [t["title"] for t in client.get("/api/overview").json()["todo"]]
    assert "Check your cover and make a nomination" in titles


def test_interview_preview_shows_the_stage(client):
    a = answers(client)
    a.update(salary_basis="net", monthly_income=4_000)
    r = client.post("/api/interview/preview", json={"answers": a}).json()
    assert r["stage"]["label"] == "Settling down"
    assert r["profile"]["monthly_income"] == 5_000 and r["profile"]["take_home"] == 4_000
    est = client.get("/api/interview/cpf-estimate",
                     params={"age": 30, "monthly_income": 4_000, "salary_basis": "net"}).json()
    assert est == client.get("/api/interview/cpf-estimate",
                             params={"age": 30, "monthly_income": 5_000}).json()
