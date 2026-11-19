"""Turns a saved plan into the figures each screen needs, as plain JSON.

Everything here is a thin layer over the `fa` package, which does the
financial work and is shared with the Streamlit app.
"""

import json
from dataclasses import asdict, dataclass
from datetime import date
from functools import lru_cache

import numpy as np

from fa import constants as c
from fa import goals as goal_engine
from fa import cpf, invest, store
from fa.discovery import STAGES
from fa import spending as sp
from fa.goals import Assessment, Goal
from fa.plan import Plan, build, todo
from fa.profile import ClientProfile


@lru_cache(maxsize=256)
def _plan_for(profile_json: str) -> Plan:
    """Building a plan runs 2,000 simulations, so identical profiles share one."""
    return build(ClientProfile(**json.loads(profile_json)))


@dataclass
class Context:
    user: str
    state: dict
    profile: ClientProfile
    goals: list[Goal]
    plan: Plan
    assessments: list[Assessment]


def context(user: str, state: dict, today: date) -> Context:
    p = store.profile_of(state)
    goals = store.goals_of(state)
    goal_engine.sync(goals, p)
    store.set_goals(state, goals)
    pl = _plan_for(json.dumps(asdict(p), sort_keys=True))
    return Context(user, state, p, goals, pl, [goal_engine.assess(g, pl, today) for g in goals])


def r(x: float, places: int = 0) -> float:
    return round(float(x), places) if places else float(round(float(x)))


# ---- Shapes ----------------------------------------------------------------

def profile_json(ctx: Context) -> dict:
    p, pl = ctx.profile, ctx.plan
    return {
        **ctx.state["profile"],
        "confirmed": ctx.state["profile_confirmed"],
        "updated": ctx.state["profile_updated"],
        "derived": {"take_home": r(pl.take_home), "net_worth": r(pl.net_worth),
                    "partner_take_home": r(cpf.take_home(p.age, p.partner_income)),
                    "stage": stage_json(p) or {"key": ""},
                    "household_income": r(p.household_income), "cpf_total": r(p.cpf_total),
                    "risk_label": pl.risk_label},
    }


def goal_json(a: Assessment) -> dict:
    g = a.goal
    return {
        **g.to_dict(), "label": goal_engine.KINDS[g.kind][0],
        "target": r(a.target), "saved": r(a.saved), "status": a.status,
        "progress": r(a.progress, 3), "required_monthly": r(a.required_monthly),
        "monthly_now": r(a.monthly), "auto_monthly": r(a.auto_monthly),
        "shortfall": r(a.shortfall), "vehicle": a.vehicle, "years": r(a.years, 1),
        "real_rate": r(a.real_rate, 4),
        "finish_year": a.finish_year, "lessons": a.lessons, "steps": a.steps,
        "schemes": a.schemes, "page": a.page, "pace": a.pace,
    }


def stage_json(p: ClientProfile) -> dict | None:
    s = STAGES.get(p.life_stage)
    return s and {"key": p.life_stage, "label": s.label, "focus": s.focus}


def overview(ctx: Context) -> dict:
    pl, items = ctx.plan, ctx.assessments
    money = goal_engine.budget(items, pl.take_home, ctx.profile.monthly_expenses)
    return {
        "net_worth": r(pl.net_worth),
        "take_home": r(pl.take_home),
        "budget": {k: (v if isinstance(v, bool) else r(v)) for k, v in money.items()},
        "on_track": sum(a.status != "Behind" for a in items),
        "stage": stage_json(ctx.profile),
        "goals": [goal_json(a) for a in items],
        "todo": [asdict(x) for x in todo(pl, items)] if items else [],
    }


def spending_json(ctx: Context) -> dict:
    p, pl = ctx.profile, ctx.plan
    amounts = sp.clean(p.spending)
    b = sp.breakdown(amounts, pl.take_home)
    return {
        "categories": [{"key": k, "label": cat.label, "kind": cat.kind, "help": cat.help,
                        "tip": cat.tip} for k, cat in sp.CATEGORIES.items()],
        "amounts": amounts,
        "monthly_expenses": r(p.monthly_expenses),
        "guide": sp.GUIDE,
        "breakdown": None if not amounts else {
            "take_home": r(b.take_home), "needs": r(b.needs), "wants": r(b.wants),
            "left": r(b.left), "total": r(b.total),
            "checks": {k: {"share": r(share, 3), "ok": ok} for k, (share, ok) in b.checks.items()},
        },
        "flags": [{"key": k, "label": sp.CATEGORIES[k].label, "why": why,
                   "tip": sp.CATEGORIES[k].tip} for k, why in sp.flags(amounts, p)],
    }


def what_if(ctx: Context, cuts: dict) -> dict:
    p, pl = ctx.profile, ctx.plan
    amounts = sp.clean(p.spending)
    cuts = {k: max(0.0, min(float(v), amounts.get(k, 0))) for k, v in cuts.items()
            if k in sp.WANTS}
    freed = sum(cuts.values())
    rate = invest.real_return(pl.portfolio.expected_return, c.LOW_COST_FEE)
    sims = invest.simulate(p.investments, p.monthly_investment + freed,
                           pl.years_to_retire, pl.portfolio)
    return {
        "freed": r(freed), "yearly": r(freed * 12), "retire_age": p.retire_age,
        "grown": r(sp.future_value(freed, pl.years_to_retire, rate)),
        "chance": r(float((sims[:, -1] >= pl.target).mean()), 3),
        "chance_now": r(pl.success_probability, 3),
        "allocation": [{"name": n, "shortfall": r(s), "covered": r(cv)}
                       for n, s, cv in sp.allocate(freed, ctx.assessments)],
    }


def tracker(ctx: Context) -> dict:
    snaps = [{**s, "net": r(s["cash"] + s["investments"] + s["cpf"] - s["debts"])}
             for s in ctx.state["snapshots"]]
    return {"snapshots": snaps,
            "goals": [{"id": a.goal.id, "name": a.goal.name, "kind": a.goal.kind,
                       "target": r(a.target), "saved": r(a.saved), "status": a.status,
                       "progress": r(a.progress, 3)} for a in ctx.assessments]}


def cpf_json(ctx: Context) -> dict:
    pl, p = ctx.plan, ctx.profile
    con = pl.contribution
    df = pl.cpf_projection.round(0)
    return {
        "contribution": {**{k: r(v) for k, v in asdict(con).items()}, "total": r(con.total)},
        "projection": [{k.lower().replace(" ", "_"): float(v) for k, v in row.items()}
                       for row in df.to_dict("records")],
        "ra_at_65": r(pl.ra_at_65), "cpf_life_monthly": r(pl.cpf_life_monthly),
        "cpf_life_today": r(pl.cpf_life_today), "age": p.age,
        "sums": {"brs": c.BRS_2026, "frs": c.FRS_2026, "ers": c.ERS_2026},
        "ow_ceiling": c.OW_CEILING_MONTHLY, "monthly_income": r(p.monthly_income),
        "retirement_income": r(p.retirement_income), "retire_age": p.retire_age,
        "target": r(pl.target), "payout_age": c.CPF_LIFE_START_AGE, "inflation": c.INFLATION,
    }


def protection_json(ctx: Context) -> dict:
    from fa.needs import premium_budget
    pl, p = ctx.plan, ctx.profile
    gap = lambda g: {"name": g.name, "need": r(g.need), "have": r(g.have), "gap": r(g.gap),
                     "covered": r(g.covered, 3), "basis": g.basis}
    return {"emergency": gap(pl.emergency), "gaps": [gap(g) for g in pl.gaps],
            "premium_budget": r(premium_budget(p)), "has_shield_plan": p.has_shield_plan,
            "budget_share": c.INSURANCE_BUDGET_SHARE}


def investing_json(ctx: Context) -> dict:
    pl, p = ctx.plan, ctx.profile
    bands = np.percentile(pl.simulations, [10, 50, 90], axis=0)
    cheap, costly = invest.fee_drag(p.investments, p.monthly_investment, pl.years_to_retire,
                                    pl.portfolio.expected_return)
    return {
        "volatility": r(pl.portfolio.volatility, 4), "investments": r(p.investments),
        "retirement_income": r(p.retirement_income), "planning_age": c.PLANNING_AGE,
        "fees": {"low": c.LOW_COST_FEE, "typical": c.TYPICAL_ADVISED_FEE,
                 "cheap": [r(x) for x in cheap], "costly": [r(x) for x in costly]},
        "risk_label": pl.risk_label, "equity_share": pl.equity_share,
        "equity_capped": pl.equity_capped, "weights": pl.portfolio.weights,
        "expected_return": r(pl.portfolio.expected_return, 4),
        "real_return": r(invest.real_return(pl.portfolio.expected_return, c.LOW_COST_FEE), 4),
        "years": pl.years_to_retire, "retire_age": p.retire_age, "age": p.age,
        "target": r(pl.target), "success": r(pl.success_probability, 3),
        "required_monthly": r(pl.required_monthly), "monthly_investment": r(p.monthly_investment),
        "fan": {"p10": [r(x) for x in bands[0]], "p50": [r(x) for x in bands[1]],
                "p90": [r(x) for x in bands[2]]},
        "confidence": invest.CONFIDENCE,
    }


def schemes_json(ctx: Context) -> list[dict]:
    return [{"name": s.name, "category": s.category, "summary": s.summary, "url": s.url,
             "why": m.why, "value": None if m.value is None else r(m.value),
             "value_label": m.value_label} for s, m in ctx.plan.matches]
