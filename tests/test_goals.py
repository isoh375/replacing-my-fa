"""Goal parsing, costing, assessment and saved state."""

from datetime import date

import pytest

from fa import constants as c
from fa import goals, plan, store
from fa.profile import ClientProfile

TODAY = date(2026, 11, 10)
P = ClientProfile()          # 27, single, $4,500 a month


def kinds(text):
    return [g.kind for g in goals.draft_goals(text, P, TODAY)]


# ---- Reading goals from text ---------------------------------------------

def test_finds_each_goal_mentioned():
    text = ("I want to buy a BTO with my partner in 4 years, have a $35k wedding in 2028, "
            "build an emergency fund and retire at 60.")
    assert kinds(text) == ["home", "wedding", "emergency", "retirement"]


def test_reads_amounts_and_dates():
    home, wedding, _, retirement = goals.draft_goals(
        "Buy a $600,000 flat in 5 years. A $35k wedding in 2028. Emergency fund. Retire at 60.",
        P, TODAY)
    assert home.details["price"] == 600_000 and home.year == 2031
    assert wedding.target == 35_000 and wedding.year == 2028
    assert retirement.details["retire_age"] == 60


@pytest.mark.parametrize("text, kind", [
    ("pay off my credit card", "debt"),
    ("save for my kids' university", "education"),
    ("make sure my family is protected", "protect"),
    ("go on a trip to Japan", "purchase"),
    ("start investing", "wealth"),
    ("reach financial freedom", "retirement"),
])
def test_keywords(text, kind):
    assert kinds(text) == [kind]


def test_nothing_found_in_unrelated_text():
    assert kinds("hello there") == []


def test_same_goal_not_added_twice():
    assert kinds("retire early. I really want to retire") == ["retirement"]


def test_amount_units():
    assert goals._amount("save 1.5 million") == 1_500_000
    assert goals._amount("a $20,000 car") == 20_000
    assert goals._amount("in 3 years") is None


# ---- Costing --------------------------------------------------------------

def test_home_target_is_downpayment_less_grant_plus_renovation():
    assert goals.home_target(400_000, 30_000, 20_000) == 100_000 - 20_000 + 30_000


def test_loan_instalment_repays_the_loan():
    payment = goals.loan_instalment(300_000)
    balance = 300_000
    for _ in range(c.HDB_LOAN_YEARS * 12):
        balance = balance * (1 + c.HDB_LOAN_RATE / 12) - payment
    assert balance == pytest.approx(0, abs=1)


def test_level_saving_reaches_target():
    pmt = goals.level_saving(50_000, 5_000, 4, 0.02)
    monthly = 1.02 ** (1 / 12) - 1
    balance = 5_000
    for _ in range(48):
        balance = (balance + pmt) * (1 + monthly)
    assert balance == pytest.approx(50_000, rel=1e-6)
    assert goals.level_saving(10_000, 20_000, 2, 0) == 0


def test_short_goals_stay_out_of_shares():
    assert "savings account" in goals.vehicle_for(2, 0.9)[0]
    assert "equities" in goals.vehicle_for(15, 0.9)[0]


# ---- Assessment -----------------------------------------------------------

def assess(goal, profile=P):
    return goals.assess(goal, plan.build(profile), TODAY)


def test_goal_is_behind_until_enough_goes_in():
    g = goals.Goal("wedding", "Wedding", 36_000, 2029, saved=0, monthly=100)
    a = assess(g)
    assert a.status == "Behind" and a.shortfall > 0
    g.monthly = a.required_monthly
    assert assess(g).status == "On track"
    g.saved = 36_000
    assert assess(g).status == "Achieved"


def test_finish_year_follows_contribution():
    assert goals.finish_year(12_000, 0, 1_000, 0, TODAY) == 2027
    assert goals.finish_year(12_000, 0, 0, 0, TODAY) is None


def test_home_goal_counts_cpf_contributions():
    a = assess(goals.default_goal("home", P, TODAY))
    assert a.auto_monthly == pytest.approx(plan.build(P).contribution.oa / 12)
    assert a.monthly >= a.auto_monthly


def test_retirement_goal_uses_the_simulation():
    pl = plan.build(P)
    a = goals.assess(goals.default_goal("retirement", P, TODAY), pl, TODAY)
    assert a.target == pl.target and a.required_monthly == pl.required_monthly


def test_protection_goal_follows_cover():
    family = ClientProfile(dependants=2, years_of_support=20, debts=300_000)
    g = goals.default_goal("protect", family, TODAY)
    assert assess(g, family).status == "Behind"
    family.cover_death, family.cover_ci = 5_000_000, 5_000_000
    assert assess(g, family).status == "Achieved"


def test_every_kind_can_be_assessed():
    for kind in goals.KINDS:
        a = assess(goals.default_goal(kind, P, TODAY))
        assert a.lessons and a.steps and a.status in ("Achieved", "On track", "Behind")


def test_budget_flags_unaffordable_goals():
    items = [assess(goals.Goal("purchase", "Car", 200_000, 2028))]
    assert not goals.budget(items, take_home=3_600, expenses=2_200)["affordable"]


# ---- Saved state ----------------------------------------------------------

def test_retirement_goal_drives_the_profile():
    state = store.empty()
    g = goals.default_goal("retirement", P, TODAY)
    g.details["retire_age"], g.monthly = 58, 900
    store.set_goals(state, [g])
    p = store.profile_of(state)
    assert p.retire_age == 58 and p.monthly_investment == 900


def test_check_in_replaces_one_in_the_same_month():
    state = store.empty()
    store.record_snapshot(state, date(2026, 10, 3))
    store.record_snapshot(state, date(2026, 11, 3))
    state["profile"]["cash_savings"] = 99_000
    store.record_snapshot(state, date(2026, 11, 20))
    assert [s["month"] for s in state["snapshots"]] == ["2026-10", "2026-11"]
    assert state["snapshots"][-1]["cash"] == 99_000


def test_sample_state_is_complete():
    state = store.sample(TODAY)
    assert len(state["snapshots"]) == 6
    assert state["snapshots"][-1]["month"] == "2026-11"
    pl = plan.build(store.profile_of(state))
    assert all(goals.assess(g, pl, TODAY).lessons for g in store.goals_of(state))


def test_state_survives_json(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "PATH", tmp_path / "plan.json")
    monkeypatch.delenv("FA_NO_DISK", raising=False)
    state = store.sample(TODAY)
    store.save(state)
    assert store.load() == state
