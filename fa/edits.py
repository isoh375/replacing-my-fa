"""Changes to a saved plan, checked the same way wherever they come from.

The web API's pages and the adviser chat both change profiles and goals through
these functions, so a change the chat proposes is held to exactly the rules a
change typed into a form is.
"""

from datetime import date

from . import cpf
from . import goals as goal_engine
from .discovery import SALARY_BASES, STAGES
from .goals import Goal
from .invest import RISK_QUESTIONS
from .profile import ClientProfile

MAX_MONEY = 100_000_000

# The order goals are funded in: safety net, then the next few years, then later life.
FUNDING_ORDER = ["emergency", "protect", "debt", "wedding", "home", "education", "purchase",
                 "retirement", "wealth"]


class EditError(ValueError):
    """A change that can't be made, with a message saying why."""


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def changed_profile(profile: dict, changes: dict) -> dict:
    """The saved profile with these changes made, or EditError. With salary_basis
    "net", monthly_income and partner_income are read as take-home pay and stored
    before CPF."""
    fields = ClientProfile.__dataclass_fields__
    unknown = set(changes) - set(fields)
    if unknown:
        raise EditError("Unknown fields: " + ", ".join(sorted(unknown)))
    for name, value in changes.items():
        kind = fields[name].type
        if kind in (float, int) and not (_number(value) and 0 <= value <= MAX_MONEY):
            raise EditError(f"{name} must be a number of 0 or more.")
        if kind is bool and not isinstance(value, bool):
            raise EditError(f"{name} must be true or false.")
    new = {**profile, **changes}
    try:
        p = ClientProfile(**new)
    except TypeError:
        raise EditError("Some of those values aren't valid.")
    if not 18 <= p.age <= 100:
        raise EditError("Age must be between 18 and 100.")
    if not (isinstance(p.risk_answers, list) and len(p.risk_answers) == len(RISK_QUESTIONS)
            and all(_number(x) and 1 <= x <= 4 for x in p.risk_answers)):
        raise EditError(f"risk_answers must be {len(RISK_QUESTIONS)} answers from 1 to 4.")
    if p.salary_basis not in SALARY_BASES:
        raise EditError("salary_basis must be gross or net.")
    if p.life_stage not in {"", *STAGES}:
        raise EditError("life_stage must be one of " + ", ".join(STAGES) + ".")
    if not 0 <= p.dependants <= 20 or not 0 <= p.years_of_support <= 60:
        raise EditError("That number of dependants or years of support isn't valid.")
    if p.salary_basis == "net":
        for name in ("monthly_income", "partner_income"):
            if name in changes:
                new[name] = cpf.gross_from_take_home(int(p.age), float(changes[name]))
    return new


GOAL_FIELDS = {"name", "target", "year", "saved", "monthly", "retire_age", "income", "price",
               "renovation"}
_LIMITS = {"target": MAX_MONEY, "saved": MAX_MONEY, "monthly": 1_000_000, "income": 100_000,
           "price": MAX_MONEY, "renovation": 1_000_000}


def check_goal_change(ch: dict) -> dict:
    """The goal fields that were given, or EditError."""
    unknown = set(ch) - GOAL_FIELDS
    if unknown:
        raise EditError("Unknown goal fields: " + ", ".join(sorted(unknown)))
    out = {}
    for k, v in ch.items():
        if v is None:
            continue
        if k == "name":
            if not isinstance(v, str) or len(v) > 80:
                raise EditError("A goal's name must be text of 80 characters or fewer.")
        elif not (_number(v) and 0 <= v <= _LIMITS.get(k, 3000)):
            raise EditError(f"The goal's {k} isn't a valid number.")
        elif k == "retire_age" and not 19 <= v <= 80:
            raise EditError("retire_age must be between 19 and 80.")
        out[k] = v
    return out


def change_goal(goal: Goal, ch: dict, p: ClientProfile, today: date) -> None:
    """Apply checked changes to a goal. Amounts the app works out are kept in step."""
    year_now = today.year
    if "name" in ch and ch["name"].strip():
        goal.name = ch["name"].strip()
    if "monthly" in ch:
        goal.monthly = ch["monthly"]
    if goal.kind == "retirement":
        age = max(p.age + 1, int(ch.get("retire_age", goal.details["retire_age"])))
        goal.details.update(retire_age=age, income=ch.get("income", goal.details["income"]))
        goal.year = year_now + age - p.age
    elif goal.kind != "protect":
        if "year" in ch:
            goal.year = max(year_now + 1, min(year_now + 60, int(ch["year"])))
        if "saved" in ch and goal.kind != "emergency":
            goal.saved = ch["saved"]
        if goal.kind == "home":
            goal.details["price"] = ch.get("price", goal.details["price"])
            goal.details["renovation"] = ch.get("renovation", goal.details["renovation"])
            goal.target = goal_engine.home_target(goal.details["price"], goal.details["renovation"],
                                                  goal_engine.housing_grant(p))
        elif "target" in ch:
            goal.target = ch["target"]


def new_goal(kind: str, p: ClientProfile, today: date, current: list[Goal]) -> Goal:
    if kind not in goal_engine.KINDS:
        raise EditError("Unknown kind of goal: " + str(kind))
    if kind in goal_engine.ONE_ONLY and any(g.kind == kind for g in current):
        raise EditError(f"There is already a {goal_engine.KINDS[kind][0]} goal; change it instead.")
    return goal_engine.default_goal(kind, p, today)


def insert_in_order(goals: list[Goal], goal: Goal) -> list[Goal]:
    """Place a new goal where it is funded, without reordering the others."""
    rank = FUNDING_ORDER.index
    at = next((i for i, g in enumerate(goals) if rank(g.kind) > rank(goal.kind)), len(goals))
    return goals[:at] + [goal] + goals[at:]
