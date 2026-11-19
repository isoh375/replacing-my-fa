"""The goal interview: answers in, profile and goals out."""

from dataclasses import asdict
from datetime import date

import pytest

from fa import discovery as d
from fa import goals, plan, store
from fa.profile import ClientProfile

TODAY = date(2026, 11, 18)
BASE = asdict(ClientProfile())

# A filled-in fact-find: 30, single, $5,000 a month, two months of cash.
ME = {"age": 30, "monthly_income": 5_000, "annual_bonus": 5_000, "monthly_expenses": 2_500,
      "cash_savings": 5_000, "investments": 10_000, "monthly_investment": 400,
      "cpf_estimate": False, "cpf_oa": 40_000, "cpf_sa": 15_000, "cpf_ma": 18_000}


def draft(**answers):
    a = {**ME, **answers}
    p = d.profile_from_answers(a, BASE)
    return d.goals_from_answers(a, p, TODAY)


def kinds(**answers):
    return [g.kind for g in draft(**answers)]


# ---- Profile --------------------------------------------------------------

def test_answers_fill_the_profile():
    profile = dict(BASE)
    d.apply_to_profile({**ME, "situation": "partner", "partner_income": 4_000,
                        "citizen": False, "has_shield_plan": True, "cover_ci": 100_000,
                        "risk_0": 1, "retire_age": 60, "lifestyle": "Basic"}, profile)
    assert profile["age"] == 30 and profile["monthly_income"] == 5_000
    assert profile["married"] and profile["partner_income"] == 4_000
    assert not profile["citizen"] and profile["has_shield_plan"]
    assert profile["cpf_oa"] == 40_000 and profile["cover_ci"] == 100_000
    assert profile["risk_answers"][0] == 1
    assert profile["retire_age"] == 60 and profile["retirement_income"] == 1_800


def test_blank_optional_figures_become_zero():
    profile = dict(BASE)
    d.apply_to_profile({**ME, "investments": None, "cover_death": None}, profile)
    assert profile["investments"] == 0 and profile["cover_death"] == 0


def test_partner_income_ignored_when_single():
    profile = dict(BASE)
    d.apply_to_profile({**ME, "situation": "single", "partner_income": 4_000}, profile)
    assert profile["partner_income"] == 0 and not profile["married"]


def test_dependants_and_debts_reach_the_profile():
    profile = dict(BASE)
    d.apply_to_profile({**ME, "dependants": "now", "dependants_count": 2, "support_years": 18,
                        "debt": "costly", "debt_amount": 7_000,
                        "owns_property": True, "home_loan": 300_000}, profile)
    assert (profile["dependants"], profile["years_of_support"]) == (2, 18)
    assert profile["debts"] == 307_000


def test_cpf_estimate_used_when_balances_unknown():
    profile = dict(BASE)
    d.apply_to_profile({**ME, "cpf_estimate": True}, profile)
    expected = d.estimate_cpf(30, 5_000, 5_000)
    assert profile["cpf_oa"] == pytest.approx(expected["cpf_oa"])
    assert profile["cpf_oa"] > profile["cpf_ma"] > 0


def test_cpf_estimate_grows_with_age():
    young, old = d.estimate_cpf(28, 5_000), d.estimate_cpf(45, 5_000)
    assert sum(old.values()) > sum(young.values())
    assert d.estimate_cpf(22, 5_000) == {"cpf_oa": 0, "cpf_sa": 0, "cpf_ma": 0}


def test_new_users_start_blank_and_returning_users_see_their_figures():
    fresh = d.initial_answers(BASE, confirmed=False)
    assert fresh["monthly_income"] is None and fresh["age"] is None
    back = d.initial_answers({**BASE, "monthly_income": 5_250.0, "dependants": 1,
                              "years_of_support": 15}, confirmed=True)
    assert back["monthly_income"] == 5_250 and isinstance(back["monthly_income"], int)
    assert back["dependants"] == "now" and back["support_years"] == 15


def test_required_answers():
    assert d.missing(0, {"age": None}) == ["your age", "your stage of life"]
    assert d.missing(0, {"age": 30, "life_stage": "starting"}) == []
    assert d.missing(1, {**ME, "monthly_expenses": None}) == ["your monthly spending"]
    assert d.missing(1, ME) == []


# ---- Goals ----------------------------------------------------------------

def test_short_cash_gives_an_emergency_fund_and_everyone_gets_retirement():
    assert kinds() == ["emergency", "retirement"]


def test_no_emergency_goal_when_cash_already_covers_it():
    assert kinds(cash_savings=20_000) == ["retirement"]


def test_emergency_goal_explains_the_numbers():
    why = draft()[0].details["why"]
    assert "$5,000" in why and "2.0 months" in why and "3" in why


def test_goals_come_out_in_funding_order():
    assert kinds(dependants="now", debt="costly", events=["purchase", "home", "wedding"],
                 wealth=True) == ["emergency", "protect", "debt", "wedding", "home",
                                  "purchase", "retirement", "wealth"]


def test_a_child_adds_education_and_protection():
    by_kind = {g.kind: g for g in draft(events=["child"], child_years=2)}
    assert {"protect", "education"} <= set(by_kind)
    assert by_kind["education"].year == 2026 + 2 + 19


def test_answers_set_amounts_and_dates():
    g = {x.kind: x for x in draft(
        events=["wedding", "home"], wedding_years=3, wedding_amount=25_000,
        home_years=5, home_price=600_000, retire_age=58, lifestyle="Generous",
        debt="cheap", debt_amount=18_000)}
    assert (g["wedding"].target, g["wedding"].year) == (25_000, 2029)
    assert g["home"].details["price"] == 600_000 and g["home"].year == 2031
    assert g["retirement"].details["retire_age"] == 58
    assert g["retirement"].details["income"] == 5_000
    assert g["retirement"].monthly == 400
    assert (g["debt"].target, g["debt"].year) == (18_000, 2031)


def test_home_goal_uses_the_partners_income_for_the_grant():
    single = {g.kind: g for g in draft(events=["home"])}["home"]
    couple = {g.kind: g for g in draft(events=["home"], situation="partner",
                                       partner_income=2_000)}["home"]
    assert couple.target != single.target


def test_every_goal_says_which_answer_it_came_from():
    out = draft(dependants="soon", debt="cheap", events=list(d.EVENTS), wealth=True,
                extra_text="help my parents with their renovation")
    assert all(g.details.get("why") for g in out)


def test_free_text_adds_only_what_is_missing():
    out = kinds(extra_text="I want to retire early and start investing")
    assert out.count("retirement") == 1 and "wealth" in out


def test_retirement_age_is_never_in_the_past():
    g = draft(age=60, retire_age=55)[-1]
    assert g.details["retire_age"] == 61 and g.year == 2027


def test_interview_goals_can_all_be_assessed():
    a = {**ME, "dependants": "now", "debt": "costly", "events": list(d.EVENTS), "wealth": True}
    p = d.profile_from_answers(a, BASE)
    pl = plan.build(p)
    for g in d.goals_from_answers(a, p, TODAY):
        assert goals.assess(g, pl, TODAY).lessons


# ---- Running the interview again -----------------------------------------

def test_rerun_updates_existing_goals_and_keeps_progress():
    p = ClientProfile()
    old_home = goals.default_goal("home", p, TODAY)
    old_home.saved = 30_000
    old_retire = goals.default_goal("retirement", p, TODAY)
    wedding = goals.default_goal("wedding", p, TODAY)

    new = draft(events=["home", "wedding"], home_price=700_000, retire_age=55)
    merged, added, updated = d.merge([old_home, old_retire, wedding], new)

    home = next(g for g in merged if g.kind == "home")
    assert home.id == old_home.id and home.saved == 30_000
    assert home.details["price"] == 700_000
    assert next(g for g in merged if g.kind == "retirement").details["retire_age"] == 55
    assert [g.kind for g in merged].count("wedding") == 2       # weddings can repeat
    assert (added, updated) == (2, 2)                           # emergency, wedding; home, retirement


def test_saved_state_has_a_profile_date():
    assert "profile_updated" in store.empty()


def test_take_home_salary_is_stored_before_cpf():
    from fa import cpf
    assert cpf.take_home(30, 5_000) == 4_000                  # 20% employee CPF
    assert cpf.gross_from_take_home(30, 4_000) == 5_000
    assert cpf.gross_from_take_home(30, 9_000) == 9_000 + 0.2 * 8_000   # above the ceiling
    for age, net in [(25, 2_500), (58, 6_000), (66, 12_000)]:
        assert abs(cpf.take_home(age, cpf.gross_from_take_home(age, net)) - net) < 0.01

    answers = {**ME, "salary_basis": "net", "monthly_income": 4_000,
               "situation": "partner", "partner_income": 4_000}
    p = d.profile_from_answers(answers, BASE)
    assert p.monthly_income == 5_000 and p.partner_income == 5_000
    assert p.salary_basis == "net"
    back = d.initial_answers({**BASE, **{k: getattr(p, k) for k in
                              ("age", "monthly_income", "partner_income", "salary_basis")}},
                             confirmed=True)
    assert back["salary_basis"] == "net" and back["monthly_income"] == 4_000


def test_life_stage_shapes_the_goals_and_to_do_list():
    from fa import goals as goal_engine
    from fa.plan import build, todo
    established = {**ME, "life_stage": "established", "wealth": False}
    p = d.profile_from_answers(established, BASE)
    assert p.life_stage == "established"
    drafts = d.goals_from_answers(established, p, TODAY)
    wealth = [g for g in drafts if g.kind == "wealth"]
    assert wealth and "established" in wealth[0].details["why"]

    starting = {**ME, "life_stage": "starting", "wealth": False}
    assert not any(g.kind == "wealth" for g in d.goals_from_answers(starting, p, TODAY))

    plan = build(p)
    items = [goal_engine.assess(g, plan, TODAY) for g in drafts]
    assert any(a.title == "Use your tax reliefs" for a in todo(plan, items))
    assert all(set(s.events) <= set(d.EVENTS) for s in d.STAGES.values())


def test_older_profiles_get_a_stage_from_their_age():
    back = d.initial_answers({**BASE, "age": 50}, confirmed=True)
    assert back["life_stage"] == "established"
    assert d.stage_for_age(24) == "starting" and d.stage_for_age(60) == "nearing"
