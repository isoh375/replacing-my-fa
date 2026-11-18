"""The goal interview: answers in, goals out."""

from datetime import date

from fa import discovery as d
from fa import goals, plan
from fa.profile import ClientProfile

TODAY = date(2026, 11, 11)
P = ClientProfile()


def kinds(answers):
    return [g.kind for g in d.goals_from_answers(answers, P, TODAY)]


def test_default_answers_give_a_safety_net_and_retirement():
    assert kinds({}) == ["emergency", "retirement"]


def test_everyone_gets_a_retirement_goal_even_with_a_full_safety_net():
    assert kinds({"runway": 3}) == ["retirement"]


def test_goals_come_out_in_funding_order():
    answers = {"runway": 0, "dependants": "now", "debt": "costly",
               "events": ["purchase", "home", "wedding"], "wealth": True}
    assert kinds(answers) == ["emergency", "protect", "debt", "wedding", "home",
                              "purchase", "retirement", "wealth"]


def test_a_child_adds_education_and_protection():
    out = d.goals_from_answers({"events": ["child"], "child_years": 2}, P, TODAY)
    by_kind = {g.kind: g for g in out}
    assert {"protect", "education"} <= set(by_kind)
    assert by_kind["education"].year == 2026 + 2 + 19


def test_answers_set_amounts_and_dates():
    out = d.goals_from_answers({
        "events": ["wedding", "home"], "wedding_years": 3, "wedding_amount": 25_000,
        "home_years": 5, "home_price": 600_000,
        "retire_age": 58, "lifestyle": "Generous",
        "debt": "cheap", "debt_amount": 18_000}, P, TODAY)
    g = {x.kind: x for x in out}
    assert (g["wedding"].target, g["wedding"].year) == (25_000, 2029)
    assert g["home"].details["price"] == 600_000 and g["home"].year == 2031
    assert g["home"].target == goals.home_target(600_000, g["home"].details["renovation"],
                                                 goals.housing_grant(P))
    assert g["retirement"].details == {"retire_age": 58, "income": 5_000,
                                       "why": g["retirement"].details["why"]}
    assert (g["debt"].target, g["debt"].year) == (18_000, 2031)


def test_expensive_debt_gets_a_shorter_deadline():
    costly = d.goals_from_answers({"debt": "costly"}, P, TODAY)
    cheap = d.goals_from_answers({"debt": "cheap"}, P, TODAY)
    year = lambda out: next(g.year for g in out if g.kind == "debt")
    assert year(costly) < year(cheap)


def test_every_goal_says_which_answer_it_came_from():
    answers = {"runway": 0, "dependants": "soon", "debt": "cheap",
               "events": list(d.EVENTS), "wealth": True,
               "extra_text": "help my parents with their renovation"}
    out = d.goals_from_answers(answers, P, TODAY)
    assert all(g.details.get("why") for g in out)


def test_free_text_adds_only_what_is_missing():
    out = kinds({"extra_text": "I want to retire early and start investing"})
    assert out.count("retirement") == 1 and "wealth" in out


def test_retirement_age_is_never_in_the_past():
    older = ClientProfile(age=60)
    g = d.goals_from_answers({"retire_age": 55}, older, TODAY)[-1]
    assert g.details["retire_age"] == 61 and g.year == 2027


def test_interview_facts_reach_the_profile():
    profile = {"dependants": 0, "years_of_support": 0, "debts": 0}
    d.apply_to_profile({"dependants": "now", "dependants_count": 2, "support_years": 18,
                        "debt": "costly", "debt_amount": 7_000}, profile)
    assert profile == {"dependants": 2, "years_of_support": 18, "debts": 7_000}


def test_interview_goals_can_all_be_assessed():
    answers = {"runway": 0, "dependants": "now", "debt": "costly",
               "events": list(d.EVENTS), "wealth": True}
    pl = plan.build(P)
    for g in d.goals_from_answers(answers, P, TODAY):
        assert goals.assess(g, pl, TODAY).lessons
