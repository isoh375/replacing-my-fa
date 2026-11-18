"""Checks against published figures and hand-worked cases."""

import pytest

from fa import constants as c
from fa import cpf, invest, needs, plan, schemes, tax
from fa.profile import ClientProfile


# ---- CPF ------------------------------------------------------------------

def test_contribution_under_55_is_37_percent():
    con = cpf.annual_contribution(30, 5_000)
    assert con.employee == pytest.approx(5_000 * 12 * 0.20)
    assert con.employer == pytest.approx(5_000 * 12 * 0.17)
    assert con.oa + con.sa_ra + con.ma == pytest.approx(con.total)


def test_wage_ceiling_caps_contributions():
    assert cpf.annual_contribution(30, 12_000).total == pytest.approx(8_000 * 12 * 0.37)


def test_bonus_limited_by_annual_ceiling():
    # 8,000 x 12 = 96,000 of ordinary wages leaves 6,000 of bonus subject to CPF.
    con = cpf.annual_contribution(30, 8_000, annual_bonus=50_000)
    assert con.total == pytest.approx(102_000 * 0.37)


@pytest.mark.parametrize("age", [30, 40, 48, 53, 58, 63, 68, 75])
def test_allocation_adds_up_to_contribution_rate(age):
    con = cpf.annual_contribution(age, 4_000)
    assert con.oa + con.sa_ra + con.ma == pytest.approx(con.total)


def test_cpf_life_estimate_matches_cpf_board_illustration():
    # CPF Board: the 2026 FRS set aside at 55 pays about $1,780 a month from 65.
    df = cpf.project(55, 0, 0, c.FRS_2026, 0)
    payout = cpf.cpf_life_monthly_payout(df.iloc[-1]["RA"])
    assert payout == pytest.approx(1_780, rel=0.05)


def test_retirement_account_created_at_55_up_to_frs():
    df = cpf.project(50, 0, 300_000, 400_000, 0).set_index("Age")
    at_55 = df.loc[55]
    assert at_55["SA"] == 0
    assert at_55["RA"] == pytest.approx(at_55["Full Retirement Sum"])
    assert at_55["OA"] > df.loc[54, "OA"]          # excess SA moved to OA


def test_contributions_after_55_go_to_oa_once_ra_is_full():
    df = cpf.project(55, 6_000, 0, c.FRS_2026, 0).set_index("Age")
    no_work = cpf.project(55, 0, 0, c.FRS_2026, 0).set_index("Age")
    # MediSave is far below its cap here, so working must not add to the RA.
    assert df.loc[60, "RA"] == pytest.approx(no_work.loc[60, "RA"], rel=0.01)
    assert df.loc[60, "OA"] > 0


def test_medisave_never_exceeds_basic_healthcare_sum():
    df = cpf.project(30, 8_000, 0, 0, 78_000)
    for t, ma in enumerate(df["MA"]):
        assert ma <= c.BHS_2026 * (1 + c.SUMS_GROWTH) ** t + 1


# ---- Tax ------------------------------------------------------------------

def test_income_tax_matches_iras_table():
    assert tax.income_tax(20_000) == 0
    assert tax.income_tax(40_000) == pytest.approx(550)
    assert tax.income_tax(80_000) == pytest.approx(3_350)
    assert tax.income_tax(120_000) == pytest.approx(7_950)
    assert tax.income_tax(320_000) == pytest.approx(44_550)


def test_marginal_rate():
    assert tax.marginal_rate(50_000) == 0.07
    assert tax.marginal_rate(100_000) == 0.115


# ---- Needs analysis -------------------------------------------------------

def test_rule_of_thumb_gaps():
    p = ClientProfile(monthly_income=5_000, annual_bonus=0, cover_death=100_000)
    rule, _, ci = needs.protection_gaps(p)
    assert rule.need == 9 * 60_000 and rule.gap == 440_000
    assert ci.need == 4 * 60_000


def test_no_dependants_and_no_debt_means_no_death_need():
    p = ClientProfile(dependants=0, debts=0)
    assert needs.death_need_from_circumstances(p) == 0


def test_dependants_and_mortgage_create_a_need():
    p = ClientProfile(dependants=2, years_of_support=20, debts=400_000)
    assert needs.death_need_from_circumstances(p) > 400_000


def test_emergency_fund_is_six_months_with_dependants():
    assert needs.emergency_fund(ClientProfile(dependants=1, monthly_expenses=3_000)).need == 18_000
    assert needs.emergency_fund(ClientProfile(dependants=0, monthly_expenses=3_000)).need == 9_000


# ---- Investing ------------------------------------------------------------

def test_risk_profile_bands():
    assert invest.risk_profile([1, 1, 1, 1, 1])[0] == "Conservative"
    assert invest.risk_profile([4, 4, 4, 4, 4])[0] == "Aggressive"


def test_portfolio_weights_sum_to_one():
    for equity in (0.2, 0.5, 0.7, 0.9, 1.0):
        assert sum(invest.model_portfolio(equity).weights.values()) == pytest.approx(1)


def test_simulation_median_tracks_steady_growth():
    port = invest.model_portfolio(0.5)
    sims = invest.simulate(10_000, 500, 20, port, n_paths=4_000)
    steady, _ = invest.fee_drag(10_000, 500, 20, port.expected_return)
    assert sims.shape == (4_000, 21)
    assert sims[:, -1].mean() == pytest.approx(steady[-1], rel=0.05)


def test_required_saving_hits_the_confidence_level():
    port = invest.model_portfolio(0.7)
    pmt = invest.required_monthly_saving(500_000, 20_000, 25, port)
    sims = invest.simulate(20_000, pmt, 25, port)
    assert (sims[:, -1] >= 500_000).mean() == pytest.approx(invest.CONFIDENCE, abs=0.01)


def test_no_saving_needed_when_already_there():
    assert invest.required_monthly_saving(1_000, 500_000, 10, invest.model_portfolio(0.5)) == 0


def test_retiring_earlier_needs_more():
    assert invest.retirement_target(3_000, 1_500, 60) > invest.retirement_target(3_000, 1_500, 65)


def test_higher_fees_leave_less():
    cheap, costly = invest.fee_drag(0, 500, 30, 0.06)
    assert cheap[-1] > costly[-1]


# ---- Schemes --------------------------------------------------------------

def _names(p):
    return {s.name for s, _ in schemes.matched_schemes(p)}


def test_ehg_table():
    assert schemes.ehg_amount(1_500, single=False) == 120_000
    assert schemes.ehg_amount(9_000, single=False) == 5_000
    assert schemes.ehg_amount(9_001, single=False) == 0
    assert schemes.ehg_amount(750, single=True) == 60_000
    assert schemes.ehg_amount(4_500, single=True) == 2_500


def test_married_first_timers_get_bto_and_ehg():
    p = ClientProfile(age=28, married=True, monthly_income=3_500, partner_income=3_000)
    assert {"Build-To-Order (BTO) flats", "Enhanced CPF Housing Grant"} <= _names(p)


def test_homeowner_gets_no_housing_schemes():
    p = ClientProfile(age=40, married=True, owns_property=True, first_timer=False)
    assert not any(s.category == "Housing" for s, _ in schemes.matched_schemes(p))


def test_srs_only_for_higher_earners():
    assert "Supplementary Retirement Scheme (SRS)" not in _names(ClientProfile(monthly_income=3_000))
    assert "Supplementary Retirement Scheme (SRS)" in _names(ClientProfile(monthly_income=9_000))


# ---- Whole plan -----------------------------------------------------------

def test_plan_builds_for_default_client():
    pl = plan.build(ClientProfile())
    assert 0 <= pl.success_probability <= 1
    assert pl.cpf_life_today < pl.cpf_life_monthly
    assert plan.actions(pl)


def test_plan_builds_at_the_edges():
    for p in (ClientProfile(age=21, retire_age=75), ClientProfile(age=60, retire_age=61),
              ClientProfile(age=57, retire_age=65, monthly_income=0, annual_bonus=0)):
        assert plan.build(p).target >= 0
