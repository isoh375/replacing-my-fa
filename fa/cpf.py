"""CPF contributions, year-by-year projection and a CPF LIFE payout estimate.

Simplifications, stated up front:
  * yearly steps: interest is paid on the opening balance plus half the year's
    contributions, rather than on the lowest balance each month;
  * all extra interest is credited to the Special Account (Retirement Account
    from 55);
  * contribution rates, the wage ceiling and interest rates stay at their
    2026 values; the retirement and healthcare sums grow at SUMS_GROWTH;
  * someone already past 55 enters their Retirement Account balance in the
    Special Account field.
"""

from dataclasses import dataclass

import pandas as pd

from . import constants as c


def _band(table, age):
    for row in table:
        if age <= row[0]:
            return row[1:]
    return table[-1][1:]


def employee_rate(age: int) -> float:
    return _band(c.CONTRIBUTION_RATES, age)[1]


def take_home(age: int, gross_monthly: float) -> float:
    """Monthly pay after the employee's CPF contribution."""
    return gross_monthly - employee_rate(age) * min(gross_monthly, c.OW_CEILING_MONTHLY)


def gross_from_take_home(age: int, net_monthly: float) -> float:
    """The salary before CPF that leaves this much take-home pay. Above the wage
    ceiling the employee's contribution is fixed, so every extra dollar is kept."""
    rate, ceiling = employee_rate(age), c.OW_CEILING_MONTHLY
    if net_monthly <= ceiling * (1 - rate):
        return net_monthly / (1 - rate)
    return net_monthly + rate * ceiling


@dataclass
class Contribution:
    employee: float
    employer: float
    oa: float
    sa_ra: float
    ma: float

    @property
    def total(self) -> float:
        return self.employee + self.employer


def annual_contribution(age: int, monthly_wage: float, annual_bonus: float = 0) -> Contribution:
    """CPF contributions for one year at a given age."""
    ordinary = min(monthly_wage, c.OW_CEILING_MONTHLY) * 12
    additional_ceiling = max(0.0, c.ANNUAL_WAGE_CEILING - ordinary)
    wages = ordinary + min(annual_bonus, additional_ceiling)

    employer_rate, employee_rate = _band(c.CONTRIBUTION_RATES, age)
    oa, sa_ra, ma = _band(c.ALLOCATION_RATES, age)
    return Contribution(
        employee=wages * employee_rate,
        employer=wages * employer_rate,
        oa=wages * oa,
        sa_ra=wages * sa_ra,
        ma=wages * ma,
    )


def _extra_interest(age, oa, sa, ma, ra):
    eligible = min(oa, c.EXTRA_INTEREST_OA_CAP) + sa + ma + ra
    extra = c.EXTRA_INTEREST_RATE * min(eligible, c.EXTRA_INTEREST_CAP)
    if age >= 55:
        extra += c.EXTRA_INTEREST_RATE * min(eligible, c.EXTRA_INTEREST_55_CAP)
    return extra


def project(
    age: int,
    monthly_wage: float,
    oa: float,
    sa: float,
    ma: float,
    *,
    annual_bonus: float = 0,
    wage_growth: float = 0.03,
    stop_work_age: int = 65,
    oa_housing_monthly: float = 0,
    end_age: int = c.CPF_LIFE_START_AGE,
) -> pd.DataFrame:
    """Balances at the start of each year of age, from `age` to `end_age`."""
    ra = 0.0
    frs_cohort = None
    if age > 55:                       # RA already exists
        ra, sa = sa, 0.0
        frs_cohort = c.FRS_2026

    rows = []
    for t, a in enumerate(range(age, end_age + 1)):
        growth = (1 + c.SUMS_GROWTH) ** t
        frs, bhs = c.FRS_2026 * growth, c.BHS_2026 * growth

        if a == 55 and frs_cohort is None:
            # Retirement Account is created: SA first, then OA, up to the FRS.
            frs_cohort = frs
            from_sa = min(sa, frs_cohort)
            from_oa = min(oa, frs_cohort - from_sa)
            ra = from_sa + from_oa
            oa += (sa - from_sa) - from_oa
            sa = 0.0

        rows.append({"Age": a, "OA": oa, "SA": sa, "MA": ma, "RA": ra,
                     "Full Retirement Sum": frs})
        if a == end_age:
            break

        if a < stop_work_age:
            scale = (1 + wage_growth) ** t
            con = annual_contribution(a, monthly_wage * scale, annual_bonus * scale)
            add_oa, add_sa_ra, add_ma = con.oa, con.sa_ra, con.ma
        else:
            add_oa = add_sa_ra = add_ma = 0.0
        add_oa -= min(oa_housing_monthly * 12, oa + add_oa)

        extra = _extra_interest(a, oa, sa, ma, ra)
        oa += oa * c.OA_RATE + add_oa * (1 + c.OA_RATE / 2)
        ma += ma * c.SMRA_RATE + add_ma * (1 + c.SMRA_RATE / 2)
        if a < 55:
            sa += sa * c.SMRA_RATE + add_sa_ra * (1 + c.SMRA_RATE / 2) + extra
        else:
            ra += ra * c.SMRA_RATE + extra
            # From 55, contributions only go to the RA while it is below the
            # current Full Retirement Sum; otherwise they go to the OA.
            if ra < frs:
                ra += add_sa_ra * (1 + c.SMRA_RATE / 2)
            else:
                oa += add_sa_ra * (1 + c.OA_RATE / 2)

        # MediSave is capped at the Basic Healthcare Sum; the excess flows to
        # the SA (RA from 55) while that is below the FRS, otherwise the OA.
        overflow = max(0.0, ma - bhs)
        ma -= overflow
        if a < 55 and sa < frs:
            sa += overflow
        elif a >= 55 and ra < frs:
            ra += overflow
        else:
            oa += overflow

    return pd.DataFrame(rows)


def cpf_life_monthly_payout(ra_at_65: float) -> float:
    """Rough Standard Plan payout, calibrated to CPF Board's 2026 illustration."""
    return ra_at_65 * c.CPF_LIFE_PAYOUT_RATE / 12


def to_todays_dollars(amount: float, years: float, inflation: float = c.INFLATION) -> float:
    return amount / (1 + inflation) ** years
