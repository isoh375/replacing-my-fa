from datetime import date
from types import SimpleNamespace

import pytest

from fa import advisor, store
from fa.edits import EditError

TODAY = date(2026, 6, 1)

SETUP = {
    "summary": "Set up your plan",
    "profile": {"age": 30, "life_stage": "settling", "salary_basis": "net",
                "monthly_income": 4_000, "cash_savings": 8_000},
    "spending": {"housing": 600, "groceries": 400, "dining": 300},
    "add_goals": [
        {"kind": "retirement", "retire_age": 60, "income": 3_000, "monthly": 500},
        {"kind": "home", "year": 2030, "price": 450_000, "why": "You want a BTO with your partner."},
        {"kind": "emergency"},
    ],
    "finish_setup": True,
}


def fresh() -> dict:
    return store.empty()


class FakeStream:
    """Stands in for the SDK's stream: some text, then a final message."""

    def __init__(self, text="", tool=None, stop="end_turn"):
        content = [SimpleNamespace(type="text", text=text)] if text else []
        if tool is not None:
            content.append(SimpleNamespace(type="tool_use", id="t1", name="propose_changes", input=tool))
            stop = "tool_use"
        self.text_stream = [text] if text else []
        self.final = SimpleNamespace(stop_reason=stop, content=content)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def get_final_message(self):
        return self.final


def script(monkeypatch, *turns):
    """Make the model reply with these turns, in order, and record what it was sent."""
    sent = []
    queue = list(turns)

    def fake(system, messages):
        sent.append({"system": system, "messages": list(messages)})
        return queue.pop(0)

    monkeypatch.setattr(advisor, "_stream", fake)
    return sent


def test_setup_proposal_lists_every_change_and_finishes():
    prop = advisor.propose(fresh(), SETUP, TODAY)
    lines = "\n".join(prop["lines"])
    assert "Monthly salary: $4,000 take-home ($5,000 before CPF)" in lines
    assert "Monthly spending: $1,300" in lines              # the total comes from the categories
    assert "CPF balances, estimated" in lines               # not given, so estimated
    assert "Add goal: Buy a home" in lines and prop["finish_setup"]
    assert any(e["label"] == "Take-home pay" and e["after"] == "$4,000" for e in prop["effects"])


def test_accepting_setup_saves_the_plan_in_funding_order():
    state = fresh()
    prop = advisor.propose(state, SETUP, TODAY)
    state["chat"]["messages"].append({"role": "assistant", "content": "Here it is.", "proposal": prop})
    advisor.accept(state, prop["id"], TODAY)
    assert state["profile_confirmed"] and state["snapshots"]
    assert state["profile"]["monthly_income"] == 5_000 and state["profile"]["investments"] == 0
    kinds = [g["kind"] for g in state["goals"]]
    assert kinds == ["emergency", "home", "retirement"]
    assert store.profile_of(state).retire_age == 60
    assert prop["status"] == "accepted"
    with pytest.raises(EditError):                  # it can only be accepted once
        advisor.accept(state, prop["id"], TODAY)


def test_setup_needs_the_basics():
    ask = {**SETUP, "profile": {"age": 30, "monthly_income": 4_000}}
    with pytest.raises(EditError, match="stage of life.*cash savings"):
        advisor.propose(fresh(), ask, TODAY)
    with pytest.raises(EditError, match="at least one goal"):
        advisor.propose(fresh(), {**SETUP, "add_goals": []}, TODAY)


@pytest.mark.parametrize("ask, message", [
    ({"summary": "x", "profile": {"age": 12}}, "between 18 and 100"),
    ({"summary": "x", "profile": {"cash_savings": -1}}, "0 or more"),
    ({"summary": "x", "profile": {"retire_age": 50}}, "retirement goal"),
    ({"summary": "x", "profile": {"life_stage": "midlife"}}, "life_stage"),
    ({"summary": "x", "spending": {"yachts": 900}}, "categories"),
    ({"summary": "x", "add_goals": [{"kind": "lottery"}]}, "Unknown kind"),
    ({"summary": "x", "remove_goals": ["nope"]}, "no goal"),
    ({"summary": "x"}, "doesn't change anything"),
    ({"summary": "x", "delete_everything": True}, "Unknown parts"),
])
def test_bad_proposals_are_refused(ask, message):
    with pytest.raises(EditError, match=message):
        advisor.propose(store.sample(TODAY), ask, TODAY)


def test_changes_to_a_plan_show_before_and_after():
    state = store.sample(TODAY)
    home = next(g for g in state["goals"] if g["kind"] == "home")
    wedding = next(g for g in state["goals"] if g["kind"] == "wedding")
    prop = advisor.propose(state, {
        "summary": "Pay rise", "profile": {"monthly_income": 6_000},
        "change_goals": [{"id": home["id"], "monthly": 900}], "remove_goals": [wedding["id"]]},
        TODAY)
    assert "Monthly salary (before CPF): $4,800 → $6,000" in prop["lines"]
    home_line = next(x for x in prop["lines"] if x.startswith("Change Buy a home"))
    assert "monthly saving $400 → $900" in home_line
    assert "target $147,500 → $152,500" in home_line      # a higher salary, a smaller grant
    assert "Remove goal: Wedding" in prop["lines"]
    take_home = next(e for e in prop["effects"] if e["label"] == "Take-home pay")
    assert take_home["before"] and take_home["after"] != take_home["before"]
    assert state["profile"]["monthly_income"] == 4_800      # nothing saved by proposing


def test_one_only_goals_cant_be_added_twice():
    with pytest.raises(EditError, match="already"):
        advisor.propose(store.sample(TODAY), {"summary": "x", "add_goals": [{"kind": "retirement"}]}, TODAY)


def test_undo_puts_the_plan_back_unless_it_changed_since():
    state = store.sample(TODAY)
    before = dict(state["profile"])
    prop = advisor.propose(state, {"summary": "x", "profile": {"cash_savings": 40_000}}, TODAY)
    state["chat"]["messages"].append({"role": "assistant", "content": "", "proposal": prop})
    advisor.accept(state, prop["id"], TODAY)
    assert advisor.can_undo(state)
    advisor.undo(state)
    assert state["profile"] == before and prop["status"] == "undone"
    with pytest.raises(EditError, match="nothing to undo"):
        advisor.undo(state)

    prop = advisor.propose(state, {"summary": "x", "profile": {"cash_savings": 40_000}}, TODAY)
    state["chat"]["messages"].append({"role": "assistant", "content": "", "proposal": prop})
    advisor.accept(state, prop["id"], TODAY)
    state["profile"]["debts"] = 5_000                  # changed on another page since
    assert not advisor.can_undo(state)
    with pytest.raises(EditError, match="changed since"):
        advisor.undo(state)


def test_a_reply_with_a_proposal(monkeypatch):
    state = fresh()
    sent = script(monkeypatch, FakeStream("Thanks, that's everything. ", tool=SETUP),
                  FakeStream("Have a look and accept it if it's right."))
    events = list(advisor.respond(state, "I'm 30, settling down, take home $4,000...", TODAY))
    kinds = [e["type"] for e in events]
    assert kinds.count("proposal") == 1 and "error" not in kinds
    assert "ask" not in events[kinds.index("proposal")]["proposal"]     # raw input stays server-side
    reply = state["chat"]["messages"][-1]
    assert reply["content"].startswith("Thanks") and reply["content"].endswith("right.")
    assert reply["proposal"]["status"] == "pending"
    assert "SETUP NOT FINISHED" in sent[0]["system"][2]["text"]
    tool_result = sent[1]["messages"][-1]["content"][0]
    assert tool_result["tool_use_id"] == "t1" and "Nothing is saved" in tool_result["content"]
    assert not state["profile_confirmed"]                               # still waiting for Accept

    # The next message sees the proposal described, and an unanswered one is set aside
    sent = script(monkeypatch, FakeStream("Sure."))
    list(advisor.respond(state, "Actually, wait.", TODAY))
    assert reply["proposal"]["status"] == "superseded"
    assert "[Proposal card shown: Set up your plan." in sent[0]["messages"][-2]["content"]


def test_an_invalid_proposal_goes_back_to_the_model(monkeypatch):
    state = store.sample(TODAY)
    sent = script(monkeypatch, FakeStream(tool={"summary": "x", "profile": {"age": 7}}),
                  FakeStream("Sorry, what is your age?"))
    events = list(advisor.respond(state, "Change my age", TODAY))
    assert "proposal" not in [e["type"] for e in events]
    result = sent[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "between 18 and 100" in result["content"]
    assert "GOAL IDS" in sent[0]["system"][2]["text"]


def test_service_problems_become_a_sentence(monkeypatch):
    def broken(system, messages):
        raise RuntimeError("boom")

    monkeypatch.setattr(advisor, "_stream", broken)
    state = fresh()
    events = list(advisor.respond(state, "Hello", TODAY))
    assert events == [{"type": "error", "text": "Something went wrong while answering. Please try again."}]
    assert state["chat"]["messages"][-1]["error"]
    assert advisor.history({"messages": state["chat"]["messages"] + [
        {"role": "user", "content": "Again"}]}) == [{"role": "user", "content": "Hello\n\nAgain"}]


def test_take_home_changes_compare_like_with_like():
    from fa import cpf
    state = store.sample(TODAY)
    state["profile"]["salary_basis"] = "net"
    prop = advisor.propose(state, {"summary": "x", "profile": {"monthly_income": 5_000}}, TODAY)
    was = cpf.take_home(28, 4_800)
    assert prop["lines"][0].startswith(f"Monthly salary: ${was:,.0f} → $5,000 take-home (")
