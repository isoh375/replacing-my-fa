"""Singapore schemes matched to a client's profile.

Each scheme has a rule that decides whether it applies and explains why in
the client's own numbers. Rules are deliberately conservative screens, not
eligibility rulings: every match links to the official page to confirm.
"""

from dataclasses import dataclass
from typing import Callable, Optional

from . import constants as c
from . import tax
from .profile import ClientProfile


@dataclass
class Match:
    why: str
    value: Optional[float] = None       # estimated dollar value, if it can be estimated
    value_label: str = ""


@dataclass
class Scheme:
    name: str
    category: str
    summary: str
    url: str
    news_query: str
    rule: Callable[[ClientProfile], Optional[Match]]


def ehg_amount(household_income: float, single: bool) -> float:
    """Enhanced CPF Housing Grant. Singles get half the grant at half the income."""
    income = household_income * 2 if single else household_income
    for ceiling, grant in c.EHG_FAMILY_TABLE:
        if income <= ceiling:
            return grant / 2 if single else grant
    return 0.0


def _can_buy_new_flat(p: ClientProfile) -> bool:
    if not p.citizen or p.owns_property:
        return False
    if p.married:
        return p.age >= c.BTO_MIN_AGE and p.household_income <= c.BTO_INCOME_CEILING_FAMILY
    return p.age >= c.BTO_SINGLE_MIN_AGE and p.monthly_income <= c.BTO_INCOME_CEILING_SINGLE


def _bto(p):
    if _can_buy_new_flat(p):
        ceiling = c.BTO_INCOME_CEILING_FAMILY if p.married else c.BTO_INCOME_CEILING_SINGLE
        return Match(f"You don't own a home and your income of ${p.household_income:,.0f} "
                     f"is within the ${ceiling:,} ceiling for a new flat.")
    if p.citizen and not p.owns_property and not p.married and p.age < c.BTO_SINGLE_MIN_AGE:
        years = c.BTO_SINGLE_MIN_AGE - p.age
        return Match(f"Singles can apply from {c.BTO_SINGLE_MIN_AGE}, which is {years} years "
                     "away for you. Applying with a fiancé(e) is possible from 21, so this is "
                     "worth following now.")
    return None


def _ehg(p):
    if not (_can_buy_new_flat(p) and p.first_timer):
        return None
    grant = ehg_amount(p.household_income, single=not p.married)
    if grant <= 0:
        return None
    return Match(f"As a first-timer with household income of ${p.household_income:,.0f} "
                 "a month, you fall inside the grant's income bands. At least one applicant "
                 "must have worked continuously for the past 12 months.",
                 grant, "estimated grant")


def _resale_grant(p):
    if not (p.citizen and p.first_timer and not p.owns_property):
        return None
    if p.married and p.household_income <= c.BTO_INCOME_CEILING_FAMILY:
        return Match("First-timer families buying a resale flat get $80,000 for a 4-room or "
                     "smaller flat, or $50,000 for a 5-room or larger one.", 80_000, "up to")
    if not p.married and p.age >= c.BTO_SINGLE_MIN_AGE and p.monthly_income <= c.BTO_INCOME_CEILING_SINGLE:
        return Match("First-timer singles buying a resale flat get $40,000 for a 4-room or "
                     "smaller flat, or $25,000 for a 5-room or larger one.", 40_000, "up to")
    return None


def _chargeable(p):
    return tax.chargeable_income(p.age, p.monthly_income, p.annual_bonus)


def _cpf_topup(p):
    chargeable = _chargeable(p)
    saved = tax.tax_saved(chargeable, c.CPF_TOPUP_RELIEF_SELF)
    if saved <= 0 or p.cpf_sa >= c.FRS_2026:
        return None
    return Match(f"Your Special Account is below the Full Retirement Sum, so a cash top-up of "
                 f"${c.CPF_TOPUP_RELIEF_SELF:,} earns {c.SMRA_RATE:.0%} and cuts this year's "
                 f"tax bill. The money is locked in until retirement.",
                 saved, "tax saved this year")


def _srs(p):
    chargeable = _chargeable(p)
    rate = tax.marginal_rate(chargeable)
    if rate < 0.07:
        return None
    saved = tax.tax_saved(chargeable, c.SRS_CAP)
    return Match(f"Your marginal tax rate is about {rate:.1%}, high enough for SRS to be "
                 f"worth it. Contributing the full ${c.SRS_CAP:,} reduces taxable income now; "
                 "only half of withdrawals are taxed at retirement.",
                 saved, "tax saved this year")


def _cpfis(p):
    investable = p.cpf_oa - 20_000
    if investable <= 0:
        return None
    return Match(f"You have ${investable:,.0f} in your Ordinary Account above the first "
                 "$20,000. It can be invested, but it has to beat the 2.5% it already earns "
                 "risk-free, and it may be needed for a home.",
                 investable, "investable OA")


def _ssb(p):
    return Match("Capital-guaranteed and redeemable in any month with no penalty, which makes "
                 "Singapore Savings Bonds a good home for an emergency fund beyond the first "
                 "month or two of cash.")


def _workfare(p):
    if p.citizen and p.age >= 30 and 500 <= p.monthly_income <= 3_000:
        return Match(f"You are 30 or older and earn ${p.monthly_income:,.0f} a month, inside "
                     "the $500 to $3,000 band for Workfare payouts.")
    return None


def _medishield(p):
    if p.has_shield_plan:
        return None
    return Match("MediShield Life covers you for subsidised wards in public hospitals. You "
                 "have no Integrated Shield Plan, so a private hospital or an A-class ward "
                 "would be largely out of pocket. Decide whether that matters to you.")


def _careshield(p):
    if p.age >= 30:
        return Match("From age 30 you are covered by CareShield Life, which pays a monthly "
                     "sum if you become severely disabled. Premiums come from MediSave.")
    return Match(f"You will be enrolled automatically at 30, in {30 - p.age} years. It pays "
                 "a monthly sum for severe disability, with premiums paid from MediSave.")


def _mrss(p):
    if p.citizen and p.age >= 55 and p.cpf_sa < c.BRS_2026 and p.monthly_income <= 4_000:
        return Match("You are 55 or older with retirement savings below the Basic Retirement "
                     "Sum, so the government matches cash top-ups dollar for dollar.",
                     2_000, "matched per year, up to")
    return None


SCHEMES = [
    Scheme("Build-To-Order (BTO) flats", "Housing",
           "New subsidised flats sold by HDB, balloted in launches through the year.",
           "https://www.hdb.gov.sg/residential/buying-a-flat/buying-procedure-for-new-flats",
           "HDB BTO launch", _bto),
    Scheme("Enhanced CPF Housing Grant", "Housing",
           "Up to $120,000 for first-timer families and $60,000 for singles, by income.",
           "https://www.hdb.gov.sg/residential/buying-a-flat/understanding-your-eligibility-and-housing-loan-options/flat-and-grant-eligibility",
           "Enhanced CPF Housing Grant", _ehg),
    Scheme("CPF Housing Grant for resale flats", "Housing",
           "A grant for first-timers who buy on the resale market instead of waiting for a BTO.",
           "https://www.hdb.gov.sg/residential/buying-a-flat/understanding-your-eligibility-and-housing-loan-options/flat-and-grant-eligibility",
           "HDB resale flat grant", _resale_grant),
    Scheme("CPF cash top-up (Retirement Sum Topping-Up)", "Tax and retirement",
           "Top up your own Special or Retirement Account in cash for tax relief.",
           "https://www.cpf.gov.sg/member/growing-your-savings/saving-more-with-cpf/top-up-to-enjoy-higher-retirement-payouts",
           "CPF top-up tax relief", _cpf_topup),
    Scheme("Supplementary Retirement Scheme (SRS)", "Tax and retirement",
           "A voluntary account whose contributions are deducted from taxable income.",
           "https://www.mof.gov.sg/schemes/individuals/supplementary-retirement-scheme",
           "Supplementary Retirement Scheme SRS", _srs),
    Scheme("Matched Retirement Savings Scheme", "Tax and retirement",
           "Dollar-for-dollar matching of top-ups for members with lower balances.",
           "https://www.cpf.gov.sg/member/growing-your-savings/government-support/matched-retirement-savings-scheme",
           "Matched Retirement Savings Scheme", _mrss),
    Scheme("CPF Investment Scheme", "Investing",
           "Invest Ordinary Account savings above $20,000 in approved products.",
           "https://www.cpf.gov.sg/member/growing-your-savings/earning-higher-returns/investing-your-cpf-savings",
           "CPF Investment Scheme", _cpfis),
    Scheme("Singapore Savings Bonds", "Investing",
           "Government bonds for individuals with step-up interest and no loss on early exit.",
           "https://www.mas.gov.sg/bonds-and-bills/singapore-savings-bonds",
           "Singapore Savings Bonds", _ssb),
    Scheme("Workfare Income Supplement", "Income support",
           "Cash and CPF payouts that top up the earnings of lower-wage workers.",
           "https://www.cpf.gov.sg/member/growing-your-savings/government-support/workfare-income-supplement",
           "Workfare Income Supplement", _workfare),
    Scheme("MediShield Life and Integrated Shield Plans", "Protection",
           "Basic hospital insurance for all residents, with optional private upgrades.",
           "https://www.cpf.gov.sg/member/healthcare-financing/medishield-life",
           "MediShield Life", _medishield),
    Scheme("CareShield Life", "Protection",
           "National long-term care insurance for severe disability.",
           "https://www.cpf.gov.sg/member/healthcare-financing/careshield-life",
           "CareShield Life", _careshield),
]


def matched_schemes(p: ClientProfile) -> list[tuple[Scheme, Match]]:
    out = []
    for scheme in SCHEMES:
        match = scheme.rule(p)
        if match:
            out.append((scheme, match))
    return out
