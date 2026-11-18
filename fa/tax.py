"""Resident income tax estimate, enough to value tax-relief schemes."""

from . import constants as c
from .cpf import annual_contribution


def income_tax(chargeable_income: float) -> float:
    tax, remaining = 0.0, max(0.0, chargeable_income)
    for width, rate in c.TAX_BANDS:
        slice_ = min(remaining, width)
        tax += slice_ * rate
        remaining -= slice_
        if remaining <= 0:
            break
    return tax


def marginal_rate(chargeable_income: float) -> float:
    remaining = max(0.0, chargeable_income)
    for width, rate in c.TAX_BANDS:
        if remaining < width:
            return rate
        remaining -= width
    return c.TAX_BANDS[-1][1]


def chargeable_income(age: int, monthly_income: float, annual_bonus: float = 0) -> float:
    """Employment income less the two reliefs nearly every employee gets."""
    gross = monthly_income * 12 + annual_bonus
    cpf_relief = annual_contribution(age, monthly_income, annual_bonus).employee
    return max(0.0, gross - cpf_relief - c.EARNED_INCOME_RELIEF)


def tax_saved(chargeable: float, relief: float) -> float:
    """Tax saved by claiming an extra `relief` dollars."""
    return income_tax(chargeable) - income_tax(chargeable - relief)
