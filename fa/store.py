"""The user's saved state: profile, goals and monthly check-ins.

State is a plain dict so it can be written to JSON. When the app runs on your
own computer it is saved to data/my_plan.json (ignored by git). Set the
environment variable FA_NO_DISK=1 on a shared deployment so that nothing is
written to the server and each visitor's data stays in their own session.
"""

import json
import os
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .goals import Goal, default_goal, sync
from .profile import ClientProfile

PATH = Path(__file__).resolve().parent.parent / "data" / "my_plan.json"


def disk_enabled() -> bool:
    return os.environ.get("FA_NO_DISK") != "1"


def empty() -> dict:
    return {"profile": asdict(ClientProfile()), "profile_confirmed": False,
            "profile_updated": None, "goals": [], "snapshots": []}


def load() -> dict:
    if disk_enabled() and PATH.exists():
        try:
            return {**empty(), **json.loads(PATH.read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            pass
    return empty()


def save(state: dict) -> None:
    if not disk_enabled():
        return
    PATH.parent.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def profile_of(state: dict) -> ClientProfile:
    """The profile, with the retirement goal's settings applied if there is one."""
    fields = ClientProfile.__dataclass_fields__
    p = ClientProfile(**{k: v for k, v in state["profile"].items() if k in fields})
    for g in goals_of(state):
        if g.kind == "retirement":
            p.retire_age = max(p.age + 1, int(g.details.get("retire_age", p.retire_age)))
            p.retirement_income = g.details.get("income", p.retirement_income)
            p.monthly_investment = g.monthly
    return p


def goals_of(state: dict) -> list[Goal]:
    return [Goal.from_dict(g) for g in state["goals"]]


def set_goals(state: dict, goals: list[Goal]) -> None:
    state["goals"] = [g.to_dict() for g in goals]


def record_snapshot(state: dict, when: date) -> None:
    """Store this month's balances. A second check-in in a month replaces the first."""
    p = profile_of(state)
    goals = goals_of(state)
    sync(goals, p)
    set_goals(state, goals)
    snapshot = {
        "month": when.strftime("%Y-%m"),
        "cash": p.cash_savings, "investments": p.investments, "cpf": p.cpf_total,
        "debts": p.debts, "goals": {g.id: g.saved for g in goals},
    }
    others = [s for s in state["snapshots"] if s["month"] != snapshot["month"]]
    state["snapshots"] = sorted(others + [snapshot], key=lambda s: s["month"])


def sample(today: date) -> dict:
    """A couple saving for a flat, with six months of history, for demonstration."""
    spending = {"housing": 300, "groceries": 400, "transport": 250, "phone": 45,
                "insurance": 150, "family": 400, "dining": 650, "shopping": 350,
                "entertainment": 180, "subscriptions": 70, "travel": 200}
    p = ClientProfile(age=28, married=True, partner_income=4_000, monthly_income=4_800,
                      annual_bonus=4_800, monthly_expenses=sum(spending.values()),
                      spending=spending, cash_savings=24_000,
                      investments=12_000, cpf_oa=38_000, cpf_sa=11_000, cpf_ma=14_000,
                      monthly_investment=500)
    state = {**empty(), "profile": asdict(p), "profile_confirmed": True}
    goals = [default_goal(k, p, today) for k in ("emergency", "home", "wedding", "retirement", "protect")]
    home, wedding = goals[1], goals[2]
    home.monthly, wedding.monthly, wedding.saved = 400, 700, 9_000
    wedding.year = today.year + 2

    months = [(today.year * 12 + today.month - 1 - back) for back in range(5, 0, -1)]
    for i, m in enumerate(months):
        back = 5 - i
        state["snapshots"].append({
            "month": f"{m // 12}-{m % 12 + 1:02d}",
            "cash": p.cash_savings - 650 * back,
            "investments": p.investments - 560 * back,
            "cpf": p.cpf_total - 2_250 * back,
            "debts": 0,
            "goals": {home.id: home.saved - 1_500 * back,
                      wedding.id: wedding.saved - 700 * back,
                      goals[0].id: min(p.cash_savings - 650 * back, goals[0].target),
                      goals[3].id: p.investments - 560 * back},
        })
    set_goals(state, goals)
    record_snapshot(state, today)
    return state
