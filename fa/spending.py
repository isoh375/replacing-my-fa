"""Monthly spending by category: needs against wants, and what cutting back is worth.

Spending is checked against the 50/30/20 rule (from Elizabeth Warren and Amelia
Warren Tyagi's "All Your Worth"): at most 50% of take-home pay on needs, 30% on
wants, and at least 20% saved or used to clear debt. It is a rule of thumb, not
a law, and only a starting point for a conversation about spending.
"""

from dataclasses import dataclass
from typing import Optional

from . import constants as c
from .needs import premium_budget
from .profile import ClientProfile


@dataclass(frozen=True)
class Category:
    label: str
    kind: str          # "need" or "want"
    help: str
    tip: str


CATEGORIES = {
    # Needs: hard to cut quickly, but worth checking against a benchmark.
    "housing": Category(
        "Housing", "need", "Rent, the cash part of a mortgage, utilities, conservancy charges.",
        "HDB caps loan instalments at 30% of gross income. Housing costs well above that "
        "squeeze every other goal; a cheaper place is the biggest single saving most people "
        "can make, though not a quick one."),
    "groceries": Category(
        "Groceries and everyday meals", "need", "Supermarket runs and everyday hawker or canteen meals.",
        "Supermarket house brands and planning the week's meals cut grocery bills without "
        "eating less."),
    "transport": Category(
        "Transport", "need", "MRT and bus fares, private-hire rides, taxis, and car costs.",
        "Private-hire rides add up quickly: one ride can cost as much as several days of MRT "
        "and bus trips. A car is usually the largest transport cost by far."),
    "phone": Category(
        "Phone and internet", "need", "Mobile plans and home broadband.",
        "Budget mobile operators offer large data plans for much less than the main "
        "telcos' contract plans. Check when your contract ends."),
    "insurance": Category(
        "Insurance premiums", "need", "Premiums paid in cash. Leave out MediSave-paid premiums.",
        "If premiums are more than 15% of income, check for savings or investments bundled "
        "into a policy, such as whole life or investment-linked plans. Term insurance gives "
        "the same cover for much less."),
    "family": Category(
        "Allowance to family", "need", "Money given to parents or other family each month.",
        "Usually not the place to cut. Cash top-ups to a parent's CPF Retirement Account "
        "can earn you tax relief of up to $8,000 a year."),
    "children": Category(
        "Children", "need", "Childcare, school fees, tuition and other costs of children.",
        "Check government support such as the Baby Bonus, childcare subsidies and the "
        "Child Development Account, which matches your savings."),
    "loans": Category(
        "Loan repayments", "need", "Repayments on study, car or personal loans. Not CPF.",
        "Clearing the most expensive loan first frees this money up soonest."),
    # Wants: where cutting back is quickest and easiest.
    "dining": Category(
        "Dining out and drinks", "want", "Restaurants, cafés, bubble tea, bars, food delivery.",
        "Eating at hawker centres instead of restaurants and cafés, and cooking a few more "
        "meals a week, usually costs a fraction as much."),
    "shopping": Category(
        "Shopping and personal care", "want", "Clothes, gadgets, beauty, haircuts, things for the home.",
        "Wait a week before any non-essential buy over $100. Many stop feeling necessary."),
    "entertainment": Category(
        "Entertainment and hobbies", "want", "Outings, cinema, concerts, sport, games, hobbies.",
        "Citizens and permanent residents get free entry to national museums, and libraries "
        "run free events. Look for those before paid outings."),
    "subscriptions": Category(
        "Subscriptions", "want", "Streaming, apps, gym, cloud storage and other memberships.",
        "List every subscription and cancel any you didn't use in the past month. They "
        "renew quietly."),
    "travel": Category(
        "Holidays", "want", "Average a month: a $3,600 yearly holiday is $300 a month.",
        "Set a yearly travel budget and save for it monthly so trips are never paid off "
        "on a credit card afterwards."),
    "other": Category(
        "Everything else", "want", "Gifts, red packets, donations and anything not listed.",
        "If this is large, track a month of spending in your bank app to see what it is."),
}

NEEDS = [k for k, cat in CATEGORIES.items() if cat.kind == "need"]
WANTS = [k for k, cat in CATEGORIES.items() if cat.kind == "want"]
GUIDE = {"needs": 0.50, "wants": 0.30, "saving": 0.20}


def clean(spending: dict) -> dict:
    """Known categories with a positive amount."""
    return {k: float(v) for k, v in spending.items() if k in CATEGORIES and v and v > 0}


@dataclass
class Breakdown:
    take_home: float
    needs: float
    wants: float

    @property
    def total(self) -> float:
        return self.needs + self.wants

    @property
    def left(self) -> float:
        return self.take_home - self.total

    def share(self, amount: float) -> float:
        return amount / self.take_home if self.take_home > 0 else 0.0

    @property
    def checks(self) -> dict:
        """For each part of the 50/30/20 rule: (share of take-home, within the guide?)"""
        return {
            "needs": (self.share(self.needs), self.share(self.needs) <= GUIDE["needs"]),
            "wants": (self.share(self.wants), self.share(self.wants) <= GUIDE["wants"]),
            "saving": (self.share(self.left), self.share(self.left) >= GUIDE["saving"]),
        }


def breakdown(spending: dict, take_home: float) -> Breakdown:
    s = clean(spending)
    return Breakdown(take_home, sum(s.get(k, 0) for k in NEEDS), sum(s.get(k, 0) for k in WANTS))


def flags(spending: dict, p: ClientProfile) -> list[tuple[str, str]]:
    """Needs that are high against a published benchmark: (category, why)."""
    s, out = clean(spending), []
    premiums_cap = premium_budget(p) / 12
    if s.get("insurance", 0) > premiums_cap:
        out.append(("insurance", f"Your premiums of ${s['insurance']:,.0f} a month are above "
                                 f"the ${premiums_cap:,.0f} that 15% of your income allows."))
    housing_cap = c.MORTGAGE_SERVICING_RATIO * p.household_income
    if housing_cap and s.get("housing", 0) > housing_cap:
        out.append(("housing", f"Housing at ${s['housing']:,.0f} a month is above 30% of "
                               f"your gross income (${housing_cap:,.0f})."))
    return out


def future_value(monthly: float, years: float, rate: float) -> float:
    """What saving `monthly` grows to over `years` at a steady yearly real return."""
    n = max(0, round(years * 12))
    r = (1 + rate) ** (1 / 12) - 1
    if r == 0:
        return monthly * n
    return monthly * ((1 + r) ** n - 1) / r * (1 + r)


ORDER = {"emergency": 0, "protect": 1, "debt": 2}


def allocate(freed: float, assessments: list) -> list[tuple[str, float, float]]:
    """Put money freed up each month towards goals that are behind, most urgent first.
    Returns (goal name, monthly shortfall, amount covered)."""
    behind = sorted((a for a in assessments if a.status == "Behind" and a.shortfall > 0
                     and a.goal.kind != "protect"),
                    key=lambda a: (ORDER.get(a.goal.kind, 3), a.goal.year))
    out = []
    for a in behind:
        covered = min(freed, a.shortfall)
        out.append((a.goal.name, a.shortfall, covered))
        freed -= covered
    return out


def biggest_want(spending: dict) -> Optional[str]:
    s = clean(spending)
    wants = {k: v for k, v in s.items() if k in WANTS}
    return max(wants, key=wants.get) if wants else None
