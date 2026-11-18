"""Financial needs analysis: emergency fund and protection gaps.

Two views of the death / disability need are shown side by side:
  * the MoneySense rule of thumb (9x annual income), which is what most
    advisers quote; and
  * a needs-based figure built from this client's own debts and dependants,
    which is usually lower for people with nobody relying on their income.
"""

from dataclasses import dataclass

from . import constants as c
from .profile import ClientProfile

FINAL_EXPENSES = 20_000   # funeral and estate costs


@dataclass
class Gap:
    name: str
    need: float
    have: float
    basis: str

    @property
    def gap(self) -> float:
        return max(0.0, self.need - self.have)

    @property
    def covered(self) -> float:
        return 1.0 if self.need <= 0 else min(1.0, self.have / self.need)


def emergency_fund(p: ClientProfile) -> Gap:
    months = c.EMERGENCY_FUND_MONTHS[1] if p.dependants else c.EMERGENCY_FUND_MONTHS[0]
    return Gap(
        "Emergency fund",
        need=months * p.monthly_expenses,
        have=p.cash_savings,
        basis=f"{months} months of expenses in cash"
              + (" (6 because others depend on you)" if p.dependants else ""),
    )


def _present_value(yearly: float, years: int, rate: float) -> float:
    if years <= 0:
        return 0.0
    if rate == 0:
        return yearly * years
    return yearly * (1 - (1 + rate) ** -years) / rate


def death_need_rule_of_thumb(p: ClientProfile) -> float:
    return c.DEATH_TPD_INCOME_MULTIPLE * p.annual_income


def death_need_from_circumstances(p: ClientProfile) -> float:
    """Clear the debts, replace what dependants would have lived on, less assets."""
    support = 0.0
    if p.dependants:
        # Assume the household needs 70% of current spending without you.
        support = _present_value(
            0.7 * p.monthly_expenses * 12, p.years_of_support, c.POST_RETIREMENT_REAL_RETURN
        )
    need = p.debts + support + FINAL_EXPENSES
    # CPF savings are paid out to nominees, so they count as an asset here.
    return max(0.0, need - p.liquid_assets - p.cpf_total)


def protection_gaps(p: ClientProfile) -> list[Gap]:
    rule = death_need_rule_of_thumb(p)
    actual = death_need_from_circumstances(p)
    return [
        Gap("Death and total permanent disability (rule of thumb)", rule, p.cover_death,
            f"{c.DEATH_TPD_INCOME_MULTIPLE}x annual income, the MoneySense guideline"),
        Gap("Death and total permanent disability (your circumstances)", actual, p.cover_death,
            "debts + dependants' living costs + final expenses, less savings and CPF"),
        Gap("Critical illness", c.CI_INCOME_MULTIPLE * p.annual_income, p.cover_ci,
            f"{c.CI_INCOME_MULTIPLE}x annual income, about four years of recovery time"),
    ]


def premium_budget(p: ClientProfile) -> float:
    """Most to spend on protection each year under the MoneySense guideline."""
    return c.INSURANCE_BUDGET_SHARE * p.annual_income


def savings_rate(p: ClientProfile, employee_cpf_monthly: float) -> float:
    take_home = p.monthly_income - employee_cpf_monthly
    if take_home <= 0:
        return 0.0
    return (take_home - p.monthly_expenses) / take_home
