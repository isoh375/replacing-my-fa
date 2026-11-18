"""Financial goals: reading them from plain text, costing them, and assessing progress.

All goal amounts are in today's dollars. A goal's required saving is worked out
at a steady real return for the place the money should be kept, which depends
on how soon it is needed.
"""

import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Optional

from . import constants as c
from . import invest, needs
from .profile import ClientProfile
from .schemes import ehg_amount

# kind -> (label, words that suggest it). Order matters: earlier kinds win.
KINDS = {
    "emergency": ("Emergency fund", ["emergency", "rainy day", "safety net", "buffer"]),
    "retirement": ("Retire comfortably", ["retire", "retirement", "stop working",
                                          "financial independence", "financial freedom"]),
    "home": ("Buy a home", ["bto", "hdb", "flat", "house", "home", "condo", "property"]),
    "wedding": ("Wedding", ["wedding", "marry", "married", "marriage", "engagement"]),
    "education": ("Children's education", ["child", "children", "kid", "kids", "baby",
                                           "university", "education", "school"]),
    "debt": ("Clear my debts", ["debt", "debts", "loan", "loans", "credit card", "owe"]),
    "protect": ("Protect my family", ["insurance", "insure", "insured", "protect",
                                      "protected", "coverage"]),
    "purchase": ("Big purchase or trip", ["car", "travel", "trip", "holiday", "vacation",
                                          "renovation", "renovate", "buy"]),
    "wealth": ("Grow my wealth", ["invest", "investing", "wealth", "rich", "million",
                                  "passive income", "save more", "grow my money"]),
}
ONE_ONLY = {"emergency", "retirement", "protect", "debt"}


@dataclass
class Goal:
    kind: str
    name: str
    target: float = 0.0          # today's dollars; worked out live for retirement and protect
    year: int = 0                # when the money is needed
    saved: float = 0.0
    monthly: float = 0.0         # what the user puts towards it each month
    details: dict = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Goal":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


# ---- Costing --------------------------------------------------------------

def home_target(price: float, renovation: float, grant: float) -> float:
    """Money needed upfront: the part the loan won't cover, plus renovation, less grants."""
    return max(0.0, (1 - c.HDB_LOAN_TO_VALUE) * price - grant) + renovation


def loan_instalment(principal: float, rate: float = c.HDB_LOAN_RATE,
                    years: int = c.HDB_LOAN_YEARS) -> float:
    monthly = rate / 12
    n = years * 12
    return principal * monthly / (1 - (1 + monthly) ** -n)


def housing_grant(p: ClientProfile) -> float:
    if not (p.citizen and p.first_timer and not p.owns_property):
        return 0.0
    return ehg_amount(p.household_income, single=not p.married)


def default_goal(kind: str, p: ClientProfile, today: date) -> Goal:
    """A sensible first draft of a goal, for the user to correct."""
    label = KINDS[kind][0]
    y = today.year
    if kind == "emergency":
        need = needs.emergency_fund(p).need
        return Goal(kind, label, need, y + 1, saved=min(p.cash_savings, need))
    if kind == "retirement":
        return Goal(kind, label, 0, y + max(1, p.retire_age - p.age), saved=p.investments,
                    monthly=p.monthly_investment,
                    details={"retire_age": p.retire_age, "income": p.retirement_income})
    if kind == "home":
        details = {"price": c.DEFAULT_FLAT_PRICE, "renovation": c.DEFAULT_RENOVATION}
        target = home_target(details["price"], details["renovation"], housing_grant(p))
        return Goal(kind, label, target, y + 4, saved=p.cpf_oa, details=details)
    if kind == "debt":
        return Goal(kind, label, p.debts or 10_000, y + 3)
    if kind == "protect":
        return Goal(kind, label, 0, y + 1)
    amount, years = {"wedding": (c.DEFAULT_WEDDING, 3), "education": (c.DEFAULT_EDUCATION, 18),
                     "purchase": (c.DEFAULT_PURCHASE, 2), "wealth": (c.DEFAULT_WEALTH, 10)}[kind]
    return Goal(kind, label, amount, y + years)


# ---- Reading goals from plain text ---------------------------------------

_AMOUNT = re.compile(
    r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?(k|m|million|thousand)?\b"
    r"|(\d[\d,]*(?:\.\d+)?)\s?(k|m|million|thousand)\b", re.I)
_MULTIPLIER = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}


def _amount(text: str) -> Optional[float]:
    match = _AMOUNT.search(text)
    if not match:
        return None
    number, unit = (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(4))
    return float(number.replace(",", "")) * _MULTIPLIER.get((unit or "").lower(), 1)


def _when(text: str, p: ClientProfile, today: date) -> tuple[Optional[int], Optional[int]]:
    """(calendar year, age) mentioned in the text, if any."""
    if m := re.search(r"\bin (\d{1,2}) (?:more )?years?\b", text):
        return today.year + int(m.group(1)), None
    if m := re.search(r"\b(?:by|in|before) (20\d\d)\b", text):
        return int(m.group(1)), None
    if m := re.search(r"\b(?:at|by|before|when i(?: a|')m|when i turn) (?:age )?(\d\d)\b", text):
        age = int(m.group(1))
        if age > p.age:
            return today.year + age - p.age, age
    return None, None


def _kind_of(clause: str) -> Optional[str]:
    for kind, (_, words) in KINDS.items():
        if any(re.search(rf"\b{re.escape(w)}\b", clause) for w in words):
            return kind
    return None


def draft_goals(text: str, p: ClientProfile, today: date) -> list[Goal]:
    """Turn a free-text description into draft goals, one per thing mentioned."""
    goals, seen = [], set()
    for clause in re.split(r"[;!?\n]|[.,](?!\d)| and | then | also ", text.lower()):
        kind = _kind_of(clause)
        if not kind or (kind in seen and kind != "purchase"):
            continue
        seen.add(kind)
        goal = default_goal(kind, p, today)
        amount = _amount(clause)
        year, age = _when(clause, p, today)
        if year:
            goal.year = max(year, today.year + 1)
        if kind == "retirement":
            if age:
                goal.details["retire_age"] = age
            if amount:      # read as a monthly income if small, ignored otherwise
                goal.details["income"] = amount if amount < 30_000 else goal.details["income"]
        elif kind == "home" and amount:
            if amount >= 150_000:
                goal.details["price"] = amount
                goal.target = home_target(amount, goal.details["renovation"], housing_grant(p))
            else:
                goal.target = amount
        elif amount and kind not in ("protect", "emergency"):
            goal.target = amount
        goals.append(goal)
    return goals


# ---- Assessing a goal ----------------------------------------------------

@dataclass
class Assessment:
    goal: Goal
    target: float
    saved: float
    years: float
    vehicle: str
    real_rate: float
    required_monthly: float
    monthly: float              # what goes in now, including automatic CPF
    auto_monthly: float         # the part that arrives without effort (CPF OA for a home)
    status: str                 # Achieved | On track | Behind
    finish_year: Optional[int]
    lessons: list
    steps: list
    schemes: list
    page: str = ""
    pace: str = ""              # where the current rate of saving leads

    @property
    def progress(self) -> float:
        return 1.0 if self.target <= 0 else min(1.0, self.saved / self.target)

    @property
    def shortfall(self) -> float:
        return max(0.0, self.required_monthly - self.monthly)


def level_saving(target: float, saved: float, years: float, rate: float) -> float:
    """Monthly saving that grows `saved` into `target` at a steady yearly return."""
    n = max(1, round(years * 12))
    monthly = (1 + rate) ** (1 / 12) - 1
    future = saved * (1 + monthly) ** n
    if future >= target:
        return 0.0
    annuity = n if monthly == 0 else ((1 + monthly) ** n - 1) / monthly * (1 + monthly)
    return (target - future) / annuity


def finish_year(target: float, saved: float, monthly: float, rate: float, today: date) -> Optional[int]:
    if saved >= target:
        return today.year
    if monthly <= 0 and rate <= 0:
        return None
    r = (1 + rate) ** (1 / 12) - 1
    balance = saved
    for month in range(1, 12 * 70 + 1):
        balance = (balance + monthly) * (1 + r)
        if balance >= target:
            return today.year + (today.month - 1 + month) // 12
    return None


def vehicle_for(years: float, risk_equity: float) -> tuple[str, float]:
    """Where money for a goal this far away should sit, and its real return."""
    if years < 3:
        return ("a high-interest savings account, Singapore Savings Bonds or T-bills",
                invest.real_return(c.CASH_RATE))
    equity = min(risk_equity, invest.horizon_cap(years))
    portfolio = invest.model_portfolio(equity)
    return (f"a low-cost portfolio with {equity:.0%} in equities",
            invest.real_return(portfolio.expected_return, c.LOW_COST_FEE))


def sync(goals: list[Goal], p: ClientProfile) -> None:
    """Goals whose progress is read straight from the profile."""
    for g in goals:
        if g.kind == "emergency":
            g.saved = min(p.cash_savings, g.target)
        elif g.kind == "retirement":
            g.saved = p.investments


def assess(goal: Goal, plan, today: date) -> Assessment:
    """`plan` is a fa.plan.Plan built from the same profile."""
    p: ClientProfile = plan.profile
    # "By 2028" means by the end of 2028.
    years = max(1 / 12, goal.year + 1 - today.year - (today.month - 1) / 12)
    risk_equity = invest.risk_profile(p.risk_answers)[1]
    vehicle, rate = vehicle_for(years, risk_equity)
    target, saved, monthly, auto = goal.target, goal.saved, goal.monthly, 0.0
    required = None
    lessons, steps, related, page = [], [], [], ""
    money = lambda x: f"${x:,.0f}"

    if goal.kind == "emergency":
        lessons = [
            f"Keep {c.EMERGENCY_FUND_MONTHS[0]} to {c.EMERGENCY_FUND_MONTHS[1]} months of "
            "spending in cash, more if others depend on you or your income is irregular.",
            "It exists so that a lost job or a hospital bill never forces you to sell "
            "investments at a bad time or borrow on a credit card.",
            "It comes before investing. An emergency fund is insurance, not an investment, "
            "so judge it by how quickly you can reach it, not by its return.",
        ]
        steps = [f"Keep it in {vehicle}, separate from your spending account.",
                 "Set up a transfer on payday so it fills without you thinking about it."]
        related, page = ["Singapore Savings Bonds"], "Protection"

    elif goal.kind == "retirement":
        target, required = plan.target, plan.required_monthly
        vehicle = f"a low-cost portfolio with {plan.equity_share:.0%} in equities"
        years = plan.years_to_retire
        lessons = [
            f"CPF LIFE should pay you about {money(plan.cpf_life_today)} a month in today's "
            f"dollars from {c.CPF_LIFE_START_AGE}, for life. Your own investments only "
            "need to cover the rest.",
            f"The target of {money(target)} funds {money(p.retirement_income)} a month from "
            f"{p.retire_age} to {c.PLANNING_AGE}, after CPF LIFE.",
            "Time does most of the work. Money invested in your twenties has four decades "
            "to compound; the same amount invested at 45 has two.",
            "Markets are uncertain, so the plan is judged by how often it works across "
            f"2,000 simulated futures. Yours works in {plan.success_probability:.0%} of them.",
        ]
        steps = [
            f"Invest {money(required)} a month for a 3-in-4 chance of reaching the target.",
            f"Hold it in {vehicle}, and shift towards bonds as retirement gets closer.",
            "Keep costs low. A 1.5% difference in yearly fees can take a quarter of the pot.",
        ]
        related = ["Supplementary Retirement Scheme (SRS)",
                   "CPF cash top-up (Retirement Sum Topping-Up)"]
        page = "Investing"

    elif goal.kind == "home":
        price = goal.details.get("price", c.DEFAULT_FLAT_PRICE)
        grant = housing_grant(p)
        loan = c.HDB_LOAN_TO_VALUE * price
        instalment = loan_instalment(loan)
        cap = c.MORTGAGE_SERVICING_RATIO * p.household_income
        auto = plan.contribution.oa / 12
        rate = c.OA_RATE - c.INFLATION      # savings for a flat mostly sit in the OA
        vehicle = "your CPF Ordinary Account, topped up with cash savings"
        lessons = [
            f"An HDB loan covers up to {c.HDB_LOAN_TO_VALUE:.0%} of the price. On a "
            f"{money(price)} flat you need {money(price - loan)} upfront, which can be "
            "paid from your CPF Ordinary Account, cash, or both.",
            (f"As a first-timer you could get an Enhanced CPF Housing Grant of about "
             f"{money(grant)}, which goes towards the upfront amount."
             if grant else
             "On your current details you would not get the Enhanced CPF Housing Grant, "
             "so the full upfront amount comes from your own savings."),
            f"The loan would cost about {money(instalment)} a month over "
            f"{c.HDB_LOAN_YEARS} years at {c.HDB_LOAN_RATE:.1%}. HDB caps instalments at "
            f"{c.MORTGAGE_SERVICING_RATIO:.0%} of gross household income, which is "
            f"{money(cap)} for you, so this flat is "
            + ("within your limit." if instalment <= cap else "above your limit. Look at a "
               "lower price or a bigger upfront payment."),
            "CPF used for a home is not free money: when you sell, you must return it to "
            "your own account with the interest it would have earned.",
        ]
        if not p.married and p.age + years < c.BTO_SINGLE_MIN_AGE:
            lessons.insert(0, f"Singles can only buy an HDB flat from "
                              f"{c.BTO_SINGLE_MIN_AGE}. To buy sooner you need to apply "
                              "with a partner; if that is the plan, say so on the Profile "
                              "page so both incomes and the right grant are used.")
        steps = [
            f"Your Ordinary Account already receives about {money(auto)} a month from "
            "your salary, which counts towards this goal.",
            "Apply for an HDB Flat Eligibility (HFE) letter before a sales launch; it "
            "confirms your grant and loan amounts.",
            "Keep the renovation budget in cash. CPF cannot pay for renovation.",
        ]
        related = ["Build-To-Order (BTO) flats", "Enhanced CPF Housing Grant",
                   "CPF Housing Grant for resale flats"]
        page = "Schemes and news"

    elif goal.kind == "debt":
        rate = 0.0
        vehicle = "repayments, highest interest rate first"
        lessons = [
            "Paying off a debt is a guaranteed return equal to its interest rate. Credit "
            f"card debt costs around {c.CREDIT_CARD_RATE:.0%} a year, far more than any "
            "investment can be expected to earn.",
            "List debts by interest rate and clear the most expensive first, while paying "
            "the minimum on the rest.",
            "A study loan or HDB loan near 2.6% to 4.5% is cheap debt. It is reasonable "
            "to invest alongside repaying it on schedule.",
        ]
        steps = ["Stop adding to card balances; pay each statement in full from now on.",
                 "If card debt will take over a year to clear, ask a bank about a debt "
                 "consolidation plan at a lower rate."]

    elif goal.kind == "protect":
        _, by_need, ci = plan.gaps
        target = by_need.need + ci.need
        saved = min(p.cover_death, by_need.need) + min(p.cover_ci, ci.need)
        required, monthly = 0.0, 0.0
        vehicle = "term insurance"
        lessons = [
            f"From your debts and dependants, you need about {money(by_need.need)} of "
            f"death and disability cover and {money(ci.need)} of critical illness cover.",
            "Term insurance gives the most cover per dollar. Whole life and "
            "investment-linked plans bundle in savings at a much higher cost.",
            "Buy cover for the years someone depends on your income, not for life.",
            f"A sensible ceiling for all premiums is {c.INSURANCE_BUDGET_SHARE:.0%} of "
            f"income, {money(needs.premium_budget(p))} a year for you.",
        ]
        steps = ["Compare term plans from every insurer on compareFIRST, the comparison "
                 "site run by MAS and the industry.",
                 "Check what your employer's group insurance already gives you.",
                 "Update the cover you hold on the Profile page once you have bought it."]
        related = ["MediShield Life and Integrated Shield Plans", "CareShield Life"]
        page = "Protection"

    elif goal.kind == "education":
        lessons = [
            "The target is in today's dollars. Fees rise over time, so the plan assumes "
            "your savings keep pace by being invested, not left in cash.",
            "With more than ten years to go, this money can take investment risk now and "
            "move to safer assets as the first year of fees approaches.",
            "Government top-ups to a child's Child Development Account and "
            "Post-Secondary Education Account reduce what you need to save.",
        ]
        steps = [f"Hold it in {vehicle}.", "Review the target every few years as plans firm up."]

    elif goal.kind == "wealth":
        lessons = [
            "Wealth is built by the gap between what you earn and what you spend, "
            "invested regularly for a long time. The savings rate matters more than "
            "picking the right investment.",
            "A regular savings plan into a broad index fund buys more units when prices "
            "are low and removes the temptation to time the market.",
            "Diversify across many companies and countries; no single stock or sector "
            "should be able to sink the plan.",
        ]
        steps = [f"Hold it in {vehicle}.",
                 "Automate the monthly investment so it happens before you can spend it."]
        related, page = ["Singapore Savings Bonds", "CPF Investment Scheme"], "Investing"

    else:   # wedding, purchase
        lessons = [
            "Money needed within about three years should not be in shares. A market "
            "fall just before you need it could leave you short with no time to recover.",
            "Decide the budget first and save towards it, so the event is paid for in "
            "cash and not on a personal loan.",
        ]
        steps = [f"Hold it in {vehicle}.",
                 "Open a separate account for it so progress is easy to see."]
        related = ["Singapore Savings Bonds"]

    if required is None:
        required = level_saving(target, saved, years, rate)
    monthly_total = monthly + auto
    if target > 0 and saved >= target:
        status = "Achieved"
    elif goal.kind == "protect":
        status = "Behind"
    else:
        status = "On track" if monthly_total >= required * 0.98 else "Behind"

    finish = finish_year(target, saved, monthly_total, rate, today)
    if goal.kind == "retirement":
        pace = (f"At the current pace the plan works in {plan.success_probability:.0%} of "
                f"simulated futures; the aim is {invest.CONFIDENCE:.0%}.")
    elif finish:
        pace = f"At the current pace you get there in {finish}, not {goal.year}."
    else:
        pace = "At the current pace you would not get there."
    return Assessment(
        pace=pace,
        goal=goal, target=target, saved=saved, years=years, vehicle=vehicle, real_rate=rate,
        required_monthly=required, monthly=monthly_total, auto_monthly=auto, status=status,
        finish_year=finish,
        lessons=lessons, steps=steps, schemes=related, page=page,
    )


def budget(assessments: list[Assessment], take_home: float, expenses: float) -> dict:
    """Does the monthly surplus cover what the goals need from the user's pocket?"""
    surplus = take_home - expenses
    needed = sum(max(0.0, a.required_monthly - a.auto_monthly)
                 for a in assessments if a.status != "Achieved")
    committed = sum(a.goal.monthly for a in assessments)
    return {"surplus": surplus, "needed": needed, "committed": committed,
            "spare": surplus - committed, "affordable": needed <= surplus}
