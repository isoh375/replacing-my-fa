"""Pulls the engines together into one plan and a prioritised to-do list."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import constants as c
from . import cpf, invest, needs, schemes
from .profile import ClientProfile


@dataclass
class Plan:
    profile: ClientProfile
    contribution: cpf.Contribution
    cpf_projection: pd.DataFrame
    ra_at_65: float
    cpf_life_monthly: float           # dollars of the day, at 65
    cpf_life_today: float             # in today's dollars
    emergency: needs.Gap
    gaps: list
    risk_label: str
    equity_share: float
    equity_capped: bool
    portfolio: invest.Portfolio
    years_to_retire: int
    target: float
    simulations: np.ndarray
    success_probability: float
    required_monthly: float
    matches: list

    @property
    def take_home(self) -> float:
        """Monthly pay after employee CPF, leaving the bonus out."""
        p = self.profile
        return p.monthly_income - cpf.annual_contribution(p.age, p.monthly_income).employee / 12

    @property
    def net_worth(self) -> float:
        p = self.profile
        return p.liquid_assets + p.cpf_total - p.debts


def build(p: ClientProfile) -> Plan:
    contribution = cpf.annual_contribution(p.age, p.monthly_income, p.annual_bonus)
    projection = cpf.project(
        p.age, p.monthly_income, p.cpf_oa, p.cpf_sa, p.cpf_ma,
        annual_bonus=p.annual_bonus, stop_work_age=p.retire_age,
        oa_housing_monthly=p.oa_housing_monthly,
    )
    ra_at_65 = float(projection.iloc[-1]["RA"])
    payout = cpf.cpf_life_monthly_payout(ra_at_65)
    payout_today = cpf.to_todays_dollars(payout, c.CPF_LIFE_START_AGE - p.age)

    years = max(1, p.retire_age - p.age)
    label, wanted_equity = invest.risk_profile(p.risk_answers)
    equity = min(wanted_equity, invest.horizon_cap(years))
    portfolio = invest.model_portfolio(equity)

    target = invest.retirement_target(p.retirement_income, payout_today, p.retire_age)
    sims = invest.simulate(p.investments, p.monthly_investment, years, portfolio)
    success = float((sims[:, -1] >= target).mean())
    required = invest.required_monthly_saving(target, p.investments, years, portfolio)

    return Plan(
        profile=p, contribution=contribution, cpf_projection=projection,
        ra_at_65=ra_at_65, cpf_life_monthly=payout, cpf_life_today=payout_today,
        emergency=needs.emergency_fund(p), gaps=needs.protection_gaps(p),
        risk_label=label, equity_share=equity, equity_capped=equity < wanted_equity,
        portfolio=portfolio, years_to_retire=years, target=target, simulations=sims,
        success_probability=success, required_monthly=required,
        matches=schemes.matched_schemes(p),
    )


@dataclass
class Action:
    title: str
    detail: str
    page: str


def actions(plan: Plan) -> list[Action]:
    """What a good adviser would tell this client to do, in order."""
    p, out = plan.profile, []
    spare = plan.take_home - p.monthly_expenses - p.monthly_investment
    if spare < 0:
        out.append(Action(
            "Fix the monthly shortfall first",
            f"Spending plus investing is ${-spare:,.0f} a month more than your take-home "
            f"pay of ${plan.take_home:,.0f}. Nothing else works until this is positive.",
            "Overview"))

    if plan.emergency.gap > 0:
        out.append(Action(
            "Build your emergency fund",
            f"You hold ${plan.emergency.have:,.0f} in cash against a target of "
            f"${plan.emergency.need:,.0f} ({plan.emergency.basis}). "
            f"Close the ${plan.emergency.gap:,.0f} gap before investing more.",
            "Protection"))

    if not p.has_shield_plan:
        out.append(Action(
            "Decide on hospital cover",
            "You rely on MediShield Life alone, which is sized for subsidised public wards. "
            "Either accept that or add an Integrated Shield Plan, payable from MediSave.",
            "Protection"))

    _, by_circumstances, ci = plan.gaps
    rule = plan.gaps[0]
    if by_circumstances.gap > 0:
        out.append(Action(
            "Cover the death and disability gap with term insurance",
            f"Your debts and dependants need about ${by_circumstances.need:,.0f} of cover "
            f"and you have ${by_circumstances.have:,.0f}. Term insurance closes the "
            f"${by_circumstances.gap:,.0f} gap at the lowest cost.",
            "Protection"))
    elif rule.gap > 0:
        out.append(Action(
            "Don't over-insure against death",
            f"The 9x-income rule suggests ${rule.need:,.0f} of cover, but nobody depends on "
            "your income and your savings clear your debts. Revisit when you take a "
            "mortgage or have dependants.",
            "Protection"))

    if ci.gap > 0:
        out.append(Action(
            "Add critical illness cover",
            f"A serious illness could stop your income for years. The guideline is "
            f"${ci.need:,.0f}; you have ${ci.have:,.0f}.",
            "Protection"))

    if plan.required_monthly > p.monthly_investment:
        out.append(Action(
            "Invest more for retirement",
            f"For a 3-in-4 chance of retiring at {p.retire_age} on "
            f"${p.retirement_income:,.0f} a month you need about "
            f"${plan.required_monthly:,.0f} a month invested; you are putting in "
            f"${p.monthly_investment:,.0f}. The plan currently succeeds in "
            f"{plan.success_probability:.0%} of simulations.",
            "Investing"))
    else:
        out.append(Action(
            "Stay the course on retirement",
            f"Investing ${p.monthly_investment:,.0f} a month reaches your target in "
            f"{plan.success_probability:.0%} of simulations. Keep costs low and keep going.",
            "Investing"))

    valued = [(s, m) for s, m in plan.matches if m.value and s.category != "Investing"]
    for scheme, match in sorted(valued, key=lambda sm: -sm[1].value)[:2]:
        out.append(Action(
            f"Look into: {scheme.name}",
            f"{match.why} ({match.value_label}: ${match.value:,.0f})",
            "Schemes and news"))
    return out


def todo(plan: Plan, items: list) -> list[Action]:
    """The home page's to-do list: goal shortfalls and spending first, then the
    adviser's actions. `items` are the goal assessments for this plan."""
    from . import goals as goal_engine
    from . import spending as sp

    p, out = plan.profile, []
    money = goal_engine.budget(items, plan.take_home, p.monthly_expenses)
    if not money["affordable"]:
        out.append(Action(
            "Your goals need more than you have spare",
            f"Together they need ${money['needed']:,.0f} a month and you have "
            f"${money['surplus']:,.0f} left after spending. Push a date back, lower a target, "
            "or trim spending.", "Your plan"))
    for a in items:
        if a.status == "Behind" and a.goal.kind != "protect":
            out.append(Action(
                f"Add ${a.shortfall:,.0f} a month to {a.goal.name}",
                f"It needs ${a.required_monthly:,.0f} a month to be ready by {a.goal.year}. "
                + a.pace, "Your plan"))
    if sp.clean(p.spending):
        b = sp.breakdown(p.spending, plan.take_home)
        wants_share, wants_ok = b.checks["wants"]
        if not wants_ok:
            biggest = sp.biggest_want(p.spending)
            out.append(Action(
                "Spend less on wants",
                f"Wants take {wants_share:.0%} of your take-home pay against a guide of 30%. "
                f"The biggest is {sp.CATEGORIES[biggest].label.lower()}, at "
                f"${p.spending[biggest]:,.0f} a month.", "Spending"))
    else:
        out.append(Action(
            "Break your spending into categories",
            f"You spend about ${p.monthly_expenses:,.0f} a month. Splitting it into categories "
            "shows where it goes and where you could spend less.", "Spending"))
    from .discovery import STAGES
    if p.life_stage in STAGES:
        out.append(Action(*STAGES[p.life_stage].task))
    return out + [x for x in actions(plan) if x.page != "Investing"]
