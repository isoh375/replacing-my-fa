"""Spending categories, the 50/30/20 check, and what cutting back is worth."""

from dataclasses import asdict
from datetime import date

import pytest

from fa import discovery, goals, plan
from fa import spending as sp
from fa.profile import ClientProfile

TODAY = date(2026, 11, 18)
SPEND = {"housing": 800, "groceries": 500, "transport": 200, "phone": 40,
         "dining": 600, "shopping": 300, "subscriptions": 60}


def test_every_category_is_a_need_or_a_want():
    assert set(sp.NEEDS) | set(sp.WANTS) == set(sp.CATEGORIES)
    assert all(cat.tip and cat.help for cat in sp.CATEGORIES.values())


def test_clean_drops_blanks_zeros_and_unknown_categories():
    assert sp.clean({"dining": 100, "shopping": None, "travel": 0, "yachts": 5}) == {"dining": 100}


def test_breakdown_and_the_50_30_20_check():
    b = sp.breakdown(SPEND, take_home=4_000)
    assert (b.needs, b.wants, b.left) == (1_540, 960, 1_500)
    checks = b.checks
    assert checks["needs"] == (pytest.approx(0.385), True)
    assert checks["wants"] == (pytest.approx(0.24), True)
    assert checks["saving"] == (pytest.approx(0.375), True)


def test_overspending_fails_the_saving_check():
    b = sp.breakdown({**SPEND, "dining": 2_500}, take_home=4_000)
    assert b.left < 0 and not b.checks["saving"][1] and not b.checks["wants"][1]


def test_flags_high_insurance_and_housing():
    p = ClientProfile(monthly_income=5_000, annual_bonus=0)       # 15% of income is $750 a month
    assert sp.flags({"insurance": 700, "housing": 1_400}, p) == []
    flagged = dict(sp.flags({"insurance": 900, "housing": 1_600}, p))
    assert set(flagged) == {"insurance", "housing"}


def test_future_value():
    assert sp.future_value(100, 10, 0) == 12_000
    assert sp.future_value(100, 10, 0.03) > 12_000


def test_freed_money_goes_to_the_most_urgent_goal_first():
    p = ClientProfile()
    pl = plan.build(p)
    wedding = goals.Goal("wedding", "Wedding", 30_000, TODAY.year + 2)
    emergency = goals.Goal("emergency", "Emergency fund", 20_000, TODAY.year + 1)
    out = sp.allocate(300, [goals.assess(g, pl, TODAY) for g in (wedding, emergency)])
    assert [name for name, _, _ in out] == ["Emergency fund", "Wedding"]
    assert out[0][2] == 300 and out[1][2] == 0


def test_biggest_want():
    assert sp.biggest_want(SPEND) == "dining"
    assert sp.biggest_want({"housing": 900}) is None


def test_interview_breakdown_becomes_profile_spending():
    profile = asdict(ClientProfile())
    answers = {"age": 30, "monthly_income": 5_000, "cash_savings": 5_000,
               **{f"spend_{k}": v for k, v in SPEND.items()}}
    discovery.apply_to_profile(answers, profile)
    assert profile["spending"] == SPEND
    assert profile["monthly_expenses"] == sum(SPEND.values())


def test_interview_total_only_keeps_no_breakdown():
    profile = asdict(ClientProfile())
    discovery.apply_to_profile({"age": 30, "spend_mode": "total", "monthly_expenses": 2_800,
                                "spend_dining": 500}, profile)
    assert profile["spending"] == {} and profile["monthly_expenses"] == 2_800


def test_returning_user_sees_their_categories():
    profile = {**asdict(ClientProfile()), "spending": {"dining": 450.0}}
    a = discovery.initial_answers(profile, confirmed=True)
    assert a["spend_mode"] == "breakdown" and a["spend_dining"] == 450
    assert a["spend_housing"] is None
