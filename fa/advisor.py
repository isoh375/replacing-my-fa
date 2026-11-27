"""The adviser chat: a conversation with Claude that sets up and updates the plan.

The model talks to the person, decides with them what their goals should be,
and puts that into the app through one tool, `propose_changes`. It never saves
anything itself. Every proposal is checked by the same rules as the app's forms
(fa/edits.py), costed by the app's own calculators, and shown to the person as
a card listing exactly what will change. Nothing is saved until they accept it,
and the last accepted change can be undone.

The conversation is kept in the saved plan under "chat", so it is stored (and
encrypted, if FA_ENCRYPTION_KEY is set) with the rest of the person's data.
Email addresses and account ids are never sent to the model.
"""

import copy
import hashlib
import json
import logging
import uuid
from datetime import date
from typing import Iterator

from . import cpf, explain, store
from . import goals as goal_engine
from . import spending as sp
from .discovery import STAGES, estimate_cpf
from .edits import EditError, change_goal, changed_profile, check_goal_change, insert_in_order, new_goal
from .invest import RISK_QUESTIONS
from .plan import build
from .profile import ClientProfile

MAX_STORED = 80        # messages kept in the saved conversation
MAX_TURNS = 4          # model calls per reply (each tool call costs one more)

GREETING = ("Hi! I'm here to help you plan your money, the way a good financial adviser "
            "would, but without selling you anything. I'll ask about you and what you want "
            "from life, suggest goals that fit, and set up your plan once you're happy with "
            "it.\n\nTo start: how old are you, and what's going on in your life at the moment?")
WELCOME_BACK = ("Welcome back. Ask me anything about your plan, or tell me what has changed "
                "(a new job, a goal reached, a change of plans) and I'll suggest how to "
                "update it.")
SUGGESTIONS = [
    "Explain my plan in plain English.",
    "Which goal should I fund first, and why?",
    "I've had a pay rise. What should I do with it?",
    "I'd like to add a new goal.",
]


def empty() -> dict:
    return {"messages": [], "known": [], "undo": None}


def chat_of(state: dict) -> dict:
    state["chat"] = {**empty(), **(state.get("chat") or {})}
    return state["chat"]


# ---- What the model may change -------------------------------------------------

def _money(x: float) -> str:
    return f"${x:,.0f}"


# profile field -> (JSON type, description, how to show it)
PROFILE = {
    "age": ("integer", "Age in years", "number"),
    "citizen": ("boolean", "Singapore citizen", "yes"),
    "married": ("boolean", "Married, or with a partner whose income is shared", "yes"),
    "dependants": ("integer", "How many people rely on their income", "number"),
    "years_of_support": ("integer", "How many more years the dependants need support", "number"),
    "owns_property": ("boolean", "Owns a home", "yes"),
    "first_timer": ("boolean", "First-time home buyer (affects HDB grants)", "yes"),
    "life_stage": ("string", "Their stage of life", "stage"),
    "salary_basis": ("string", "How monthly_income and partner_income are given: 'gross' "
                     "(before CPF, as on the payslip) or 'net' (take-home pay). Set it to "
                     "match what they told you; the app converts take-home to gross.", "basis"),
    "monthly_income": ("number", "Their monthly salary", "money"),
    "partner_income": ("number", "Their partner's monthly salary", "money"),
    "annual_bonus": ("number", "Bonus a year, before CPF", "money"),
    "monthly_expenses": ("number", "Total spending a month. Leave out if you give `spending`.",
                         "money"),
    "cash_savings": ("number", "Cash in the bank", "money"),
    "investments": ("number", "Investments outside CPF", "money"),
    "debts": ("number", "Everything owed, including any mortgage", "money"),
    "oa_housing_monthly": ("number", "CPF Ordinary Account used for the mortgage each month",
                           "money"),
    "cpf_oa": ("number", "CPF Ordinary Account balance", "money"),
    "cpf_sa": ("number", "CPF Special Account balance (Retirement Account from 55)", "money"),
    "cpf_ma": ("number", "CPF MediSave balance", "money"),
    "cover_death": ("number", "Life insurance cover (death and total disability)", "money"),
    "cover_ci": ("number", "Critical illness cover", "money"),
    "has_shield_plan": ("boolean", "Has an Integrated Shield hospital plan", "yes"),
    "risk_answers": ("array", "Answers to the five risk questions, each 1 to 4, in order", "risk"),
}
LABELS = {
    "age": "Age", "citizen": "Singapore citizen", "married": "Has a partner",
    "dependants": "Dependants", "years_of_support": "Years of support",
    "owns_property": "Owns a home", "first_timer": "First-time buyer", "life_stage": "Stage of life",
    "salary_basis": "Salary given as", "monthly_income": "Monthly salary (before CPF)",
    "partner_income": "Partner's salary (before CPF)", "annual_bonus": "Annual bonus",
    "monthly_expenses": "Monthly spending", "cash_savings": "Cash savings",
    "investments": "Investments", "debts": "Debts", "oa_housing_monthly": "CPF used for the mortgage",
    "cpf_oa": "CPF Ordinary Account", "cpf_sa": "CPF Special Account", "cpf_ma": "CPF MediSave",
    "cover_death": "Life cover", "cover_ci": "Critical illness cover",
    "has_shield_plan": "Integrated Shield plan", "risk_answers": "Risk answers",
}
GOAL_LABELS = {"name": "name", "target": "target", "year": "year", "saved": "saved",
               "monthly": "monthly saving", "retire_age": "retirement age",
               "income": "retirement income", "price": "home price", "renovation": "renovation"}
REQUIRED = {"age": "their age", "life_stage": "their stage of life",
            "monthly_income": "their salary", "monthly_expenses": "their monthly spending",
            "cash_savings": "their cash savings"}
_BLANK = ["partner_income", "annual_bonus", "cash_savings", "investments", "debts",
          "oa_housing_monthly", "cpf_oa", "cpf_sa", "cpf_ma", "cover_death", "cover_ci",
          "monthly_investment"]


def _show(field: str, value) -> str:
    how = PROFILE[field][2] if field in PROFILE else "money"
    if how == "money":
        return _money(value)
    if how == "yes":
        return "yes" if value else "no"
    if how == "stage":
        return STAGES[value].label if value in STAGES else "not given"
    if how == "basis":
        return "take-home pay" if value == "net" else "before CPF"
    if how == "risk":
        return ", ".join(str(x) for x in value)
    return str(value)


def _goal_props(with_id: bool) -> dict:
    props = {
        "name": {"type": "string", "description": "Short name, e.g. 'BTO flat in Punggol'"},
        "target": {"type": "number", "description": "Amount needed in today's dollars. Not used "
                   "for home (worked out from price) or retirement and protect (worked out by the app)."},
        "year": {"type": "integer", "description": "Calendar year the money is needed"},
        "saved": {"type": "number", "description": "Already put aside for this goal"},
        "monthly": {"type": "number", "description": "What they put towards it each month. For "
                    "retirement, this is what they invest each month."},
        "retire_age": {"type": "integer", "description": "Retirement goal only: age to stop work"},
        "income": {"type": "number", "description": "Retirement goal only: monthly income wanted "
                   "in retirement, in today's dollars"},
        "price": {"type": "number", "description": "Home goal only: price of the home"},
        "renovation": {"type": "number", "description": "Home goal only: renovation budget"},
    }
    if with_id:
        return {"id": {"type": "string", "description": "The goal's id from the fact sheet"},
                **props}
    return {"kind": {"type": "string", "enum": list(goal_engine.KINDS)},
            "why": {"type": "string", "description": "One sentence, in their terms, on why this "
                    "goal is in their plan"}, **props}


def _profile_schema() -> dict:
    props = {}
    for name, (kind, desc, _) in PROFILE.items():
        props[name] = {"type": kind, "description": desc}
    props["life_stage"]["enum"] = list(STAGES)
    props["salary_basis"]["enum"] = ["gross", "net"]
    props["risk_answers"]["items"] = {"type": "integer", "minimum": 1, "maximum": 4}
    return {"type": "object", "properties": props, "additionalProperties": False}


TOOL = {
    "name": "propose_changes",
    "description": (
        "Show the person a card proposing changes to their saved plan: profile figures, "
        "spending by category, and goals to add, change or remove. The app checks the changes, "
        "works out their effect with its own calculators and returns the result to you. Nothing "
        "is saved unless the person presses Accept. Use it once you and they have agreed what "
        "to change. One proposal per reply."),
    "eager_input_streaming": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {"type": "string", "description": "One short sentence for the card's "
                        "heading, e.g. 'Set up your plan' or 'Raise your home budget'"},
            "profile": {**_profile_schema(), "description": "Profile fields to set"},
            "spending": {"type": "object", "description": "Monthly spending by category; "
                         "replaces the whole breakdown and sets the total. Categories: "
                         + ", ".join(f"{k} ({v.label})" for k, v in sp.CATEGORIES.items()),
                         "additionalProperties": {"type": "number"}},
            "estimate_cpf": {"type": "boolean", "description": "Estimate the CPF balances from "
                             "age and salary, for someone who doesn't know theirs"},
            "add_goals": {"type": "array", "items": {"type": "object",
                          "properties": _goal_props(False), "required": ["kind"]}},
            "change_goals": {"type": "array", "items": {"type": "object",
                             "properties": _goal_props(True), "required": ["id"]}},
            "remove_goals": {"type": "array", "items": {"type": "string"},
                             "description": "Ids of goals to remove"},
            "finish_setup": {"type": "boolean", "description": "Only while the plan isn't set "
                             "up: accepting this proposal finishes setup and opens the plan"},
        },
        "required": ["summary"],
    },
}


# ---- Checking and costing a proposal -------------------------------------------

def _plain(state: dict) -> dict:
    return {k: v for k, v in state.items() if k != "chat"}


def _fingerprint(state: dict) -> str:
    """Identifies a saved plan, ignoring balances the app re-reads from the profile."""
    plain = copy.deepcopy(_plain(state))
    goals = store.goals_of(plain)
    goal_engine.sync(goals, store.profile_of(plain))
    store.set_goals(plain, goals)
    return hashlib.sha256(json.dumps(plain, sort_keys=True, default=str).encode()).hexdigest()


def _blank_profile() -> dict:
    """Where a new person's profile starts: no money we haven't been told about."""
    profile = store.empty()["profile"]
    profile.update({k: 0 for k in _BLANK})
    return profile


def figures(state: dict, today: date) -> dict | None:
    """The headline numbers a change can move, or None if there's no plan to cost yet."""
    try:
        p = store.profile_of(state)
        if p.monthly_income <= 0:
            return None
        goals = store.goals_of(state)
        goal_engine.sync(goals, p)
        plan = build(p)
        items = [goal_engine.assess(g, plan, today) for g in goals]
        money = goal_engine.budget(items, plan.take_home, p.monthly_expenses)
    except (ValueError, ZeroDivisionError, KeyError):
        return None
    return {
        "Take-home pay": _money(plan.take_home),
        "Left over each month": _money(money["surplus"]),
        "Goals need each month": _money(money["needed"]),
        "Can fund every goal at once": "yes" if money["affordable"] else "no",
        "Chance of reaching the retirement target": f"{plan.success_probability:.0%}",
        "Net worth including CPF": _money(plan.net_worth),
        "_goals": [f"{a.goal.name}: needs {_money(a.required_monthly)}/month, gets "
                   f"{_money(a.monthly)}/month, {a.status}" for a in items],
    }


def _goal_line(g) -> str:
    if g.kind == "retirement":
        return f"stop work at {g.details['retire_age']} on {_money(g.details['income'])} a month"
    if g.kind == "protect":
        return "insurance for the people who rely on you"
    return f"{_money(g.target)} by {g.year}"


def apply(state: dict, ask: dict, today: date) -> tuple[dict, list[str]]:
    """The state these changes would give, and a line for each change. EditError if invalid."""
    if not isinstance(ask, dict):
        raise EditError("The proposal must be an object.")
    unknown = set(ask) - set(TOOL["input_schema"]["properties"])
    if unknown:
        raise EditError("Unknown parts: " + ", ".join(sorted(unknown)))
    chat = chat_of(state)
    new = copy.deepcopy(_plain(state))
    setting_up = not state["profile_confirmed"]
    if setting_up and not chat["known"]:
        new["profile"] = _blank_profile()
    before = dict(new["profile"])
    lines = []

    # Profile
    changes = ask.get("profile") or {}
    if not isinstance(changes, dict):
        raise EditError("profile must be an object of fields.")
    bad = set(changes) - set(PROFILE)
    if bad:
        raise EditError("These can't be set on the profile: " + ", ".join(sorted(bad))
                        + ". Retirement age, retirement income and monthly investing are set "
                        "on the retirement goal.")
    changes = dict(changes)
    if (spending := ask.get("spending")) is not None:
        if not isinstance(spending, dict) or not all(
                k in sp.CATEGORIES and isinstance(v, (int, float)) and 0 <= v <= 1_000_000
                for k, v in spending.items()):
            raise EditError("spending must map these categories to amounts: "
                            + ", ".join(sp.CATEGORIES))
        amounts = sp.clean(spending)
        changes["spending"] = amounts
        if amounts:
            changes["monthly_expenses"] = float(sum(amounts.values()))
    new["profile"] = changed_profile(new["profile"], changes)
    after = new["profile"]
    for name in changes:
        if name == "spending":
            lines.append("Spending by category: " + ", ".join(
                f"{sp.CATEGORIES[k].label} {_money(v)}" for k, v in changes["spending"].items()))
            continue
        if name == "salary_basis":
            continue
        label, shown, was = LABELS[name], _show(name, after[name]), _show(name, before.get(name))
        if name in ("monthly_income", "partner_income") and after.get("salary_basis") == "net":
            label = label.replace(" (before CPF)", "")       # compare take-home with take-home
            shown = f"{_money(changes[name])} take-home ({shown} before CPF)"
            was = _money(cpf.take_home(int(before["age"]), before.get(name) or 0))
        if setting_up or before.get(name) == after[name]:
            lines.append(f"{label}: {shown}")
        else:
            lines.append(f"{label}: {was} → {shown}")

    known = set(chat["known"]) | set(changes)
    if ask.get("estimate_cpf") or (setting_up and ask.get("finish_setup")
                                   and not known & {"cpf_oa", "cpf_sa", "cpf_ma"}):
        est = estimate_cpf(int(after["age"]), after["monthly_income"], after["annual_bonus"])
        after.update(est)
        known |= set(est)
        lines.append("CPF balances, estimated from age and salary: " + ", ".join(
            f"{LABELS[k].replace('CPF ', '')} {_money(v)}" for k, v in est.items()))

    # Goals: remove, then change, then add
    goals = store.goals_of(new)
    by_id = {g.id: g for g in goals}
    for gid in ask.get("remove_goals") or []:
        if gid not in by_id:
            raise EditError(f"There is no goal with id {gid}.")
        lines.append(f"Remove goal: {by_id[gid].name}")
    goals = [g for g in goals if g.id not in set(ask.get("remove_goals") or [])]
    p = store.profile_of({**new, "goals": [g.to_dict() for g in goals]})
    for ch in ask.get("change_goals") or []:
        ch = dict(ch) if isinstance(ch, dict) else {}
        gid = ch.pop("id", None)
        g = next((x for x in goals if x.id == gid), None)
        if not g:
            raise EditError("change_goals needs the id of an existing goal.")
        old = copy.deepcopy(g)
        change_goal(g, check_goal_change(ch), p, today)
        diffs = [f"{GOAL_LABELS[k]} {_goal_value(k, _goal_attr(old, k))} → "
                 f"{_goal_value(k, _goal_attr(g, k))}"
                 for k in GOAL_LABELS if _goal_attr(old, k) != _goal_attr(g, k)]
        if diffs:
            lines.append(f"Change {old.name}: " + ", ".join(diffs))
    for ad in ask.get("add_goals") or []:
        ad = dict(ad) if isinstance(ad, dict) else {}
        why = ad.pop("why", "")
        g = new_goal(ad.pop("kind", None), p, today, goals)
        change_goal(g, check_goal_change(ad), p, today)
        if isinstance(why, str) and why.strip():
            g.details["why"] = why.strip()[:300]
        goals = insert_in_order(goals, g)
        lines.append(f"Add goal: {g.name}, {_goal_line(g)}")
        if g.kind == "retirement":
            p = store.profile_of({**new, "goals": [x.to_dict() for x in goals]})
    store.set_goals(new, goals)
    goal_engine.sync(goals, store.profile_of(new))
    store.set_goals(new, goals)

    if setting_up and ask.get("finish_setup"):
        missing = [label for name, label in REQUIRED.items() if name not in known]
        if missing:
            raise EditError("Before finishing setup, ask for " + ", ".join(missing) + ".")
        if not goals:
            raise EditError("Add at least one goal before finishing setup.")
        new["profile_confirmed"] = True
        new["profile_updated"] = today.isoformat()
        store.record_snapshot(new, today)
        lines.append("Finish setting up, and open your plan")
    elif changes:
        new["profile_updated"] = today.isoformat()
    if not lines:
        raise EditError("That proposal doesn't change anything.")
    new["_known"] = sorted(known)
    return new, lines


def _goal_attr(g, k):
    if k in ("retire_age", "income", "price", "renovation"):
        return g.details.get(k)
    return getattr(g, k)


def _goal_value(k, v):
    if v is None:
        return "none"
    return str(v) if k in ("name", "year", "retire_age") else _money(v)


def propose(state: dict, ask: dict, today: date) -> dict:
    """A proposal card: what changes and what it does to the plan. EditError if invalid."""
    new, lines = apply(state, ask, today)
    new.pop("_known")
    old = figures(state, today) if state["profile_confirmed"] else None
    after = figures(new, today)
    effects = []
    if after:
        for label, value in after.items():
            if label.startswith("_"):
                continue
            was = old.get(label) if old else None
            if was != value:
                effects.append({"label": label, "before": was, "after": value})
    summary = ask.get("summary") if isinstance(ask.get("summary"), str) else ""
    return {"id": uuid.uuid4().hex[:8], "summary": summary.strip()[:120] or "Update your plan",
            "lines": lines, "effects": effects, "goals_after": (after or {}).get("_goals", []),
            "finish_setup": bool(ask.get("finish_setup")) and not state["profile_confirmed"],
            "ask": ask, "status": "pending"}


# ---- Accepting, declining and undoing -----------------------------------------

def find(state: dict, pid: str) -> dict | None:
    for m in chat_of(state)["messages"]:
        if (m.get("proposal") or {}).get("id") == pid:
            return m["proposal"]
    return None


def accept(state: dict, pid: str, today: date) -> dict:
    """Save a pending proposal. Checked again against the plan as it is now."""
    prop = find(state, pid)
    if not prop or prop["status"] != "pending":
        raise EditError("That proposal is no longer open.")
    new, _ = apply(state, prop["ask"], today)
    chat = chat_of(state)
    before = copy.deepcopy(_plain(state))
    chat["known"] = new.pop("_known")
    state.update(new)
    prop["status"] = "accepted"
    chat["undo"] = {"id": pid, "before": before, "after": _fingerprint(state)}
    return prop


def decline(state: dict, pid: str) -> dict:
    prop = find(state, pid)
    if not prop or prop["status"] != "pending":
        raise EditError("That proposal is no longer open.")
    prop["status"] = "declined"
    return prop


def undo(state: dict) -> dict:
    """Put the plan back as it was before the last accepted proposal."""
    chat = chat_of(state)
    last = chat.get("undo")
    if not last:
        raise EditError("There is nothing to undo.")
    if _fingerprint(state) != last["after"]:
        raise EditError("Your plan has changed since then, so this can't be undone. "
                        "Change it on the pages, or ask for another change here.")
    state.update(last["before"])
    chat["undo"] = None
    if prop := find(state, last["id"]):
        prop["status"] = "undone"
    return prop


# ---- The conversation ------------------------------------------------------------

ROLE = """You are the adviser inside Replacing My FA, a goals-first financial planning app \
for people in Singapore. You talk with the person to understand their situation and what they \
want from life, work out with them the best course of action for their goals, and put it into \
the app by proposing changes. The app's calculators do all the maths: CPF, take-home pay, what \
each goal costs and needs a month, insurance gaps and the retirement simulation. Your part is \
the conversation and the judgement a good, honest adviser brings.

Making changes:
- You can't change anything yourself. Use the propose_changes tool. It shows the person a card \
listing exactly what will change and the effect on their plan, with Accept and Decline buttons. \
Nothing is saved until they accept.
- Only propose figures they have told you or agreed to. Never guess a figure about them; ask. \
You may suggest targets, dates and monthly amounts, but say they are suggestions.
- Make at most one proposal per reply. After proposing, say in a sentence or two what it does \
and why, and ask them to accept it or say what to change. Don't repeat the card's lines.
- If the tool says a change isn't valid, fix it or ask them, rather than giving up.
- Goals are funded in this order: emergency fund, protection for dependants, expensive debt, \
the next few years' events (wedding, home, children, big purchases), retirement, then growing \
wealth. Suggest goals in that spirit.
- Retirement age, the monthly income they want in retirement (in today's dollars) and what \
they invest each month for it are set on the retirement goal (retire_age, income, monthly), \
not on the profile.
- If they have a partner, ask whether to plan with their partner's income; set married to \
true only if they share finances.

How to talk:
- Write for someone with no finance background, in short paragraphs or a short list, in \
Singapore dollars written like $1,200. Ask one or two questions at a time. Aim for under 200 \
words a reply unless they ask for more.
- Use only figures from the fact sheet, from what they told you, or from a tool result. Never \
invent a rate, rule or projection; the app works those out. You may do simple arithmetic and \
show it briefly. If something isn't covered, say so and name the app page that covers it \
(Home, Goals, Your plan, Spending, Tracker, Profile, Protection, CPF and retirement, \
Investing, Schemes and news).
- Explain why, not just what.
- Don't recommend specific products, funds, insurers or banks; talk about kinds of things \
(term cover, a low-cost index fund, a high-yield savings account).
- If they ask about something unrelated to their finances, say briefly that you can only help \
with their plan.
- The app is a student portfolio project, not licensed financial advice. Say so once if they \
ask what to buy or whether to act on something, not in every reply."""

ONBOARDING = f"""Their plan isn't set up yet. The app opened the conversation with: \
"{GREETING}"

Get to know them the way a good adviser would in a first meeting, a couple of questions at a \
time, in roughly this order:
1. Age, stage of life, whether they are a Singapore citizen, whether they have a partner, and \
anyone who relies on their income. The stages are: """ + "; ".join(
    f"{k} ({s.label}: {s.hint})" for k, s in STAGES.items()) + """.
2. Their monthly salary (take-home or before CPF, whichever they know; set salary_basis to \
match), any bonus, their partner's income, and roughly what they spend a month (a total, or \
by category if they know it).
3. What they have: cash savings, investments, debts and what kind, whether they own a home, \
CPF balances (if they don't know, set estimate_cpf), insurance cover.
4. What they want in the next few years and later in life. Ask open questions first, then \
suggest goals that fit their stage and answers, and agree targets and dates with them.
5. Their attitude to investment risk, using these questions (answers 1 to 4): """ + " ".join(
    f"({i}) {q} [{' / '.join(o)}]" for i, (q, o) in enumerate(RISK_QUESTIONS, 1)) + """

Then propose everything in one proposal with finish_setup set to true. It needs their age, \
stage of life, salary, spending, cash savings and at least one goal; usually include an \
emergency fund and retirement. When they accept, their plan opens, and they can come back to \
this chat at any time to change it. Aim to get there in about ten exchanges. If they want to \
move faster, propose with what you have and say what you assumed."""

ONGOING = f"""Their plan is set up; the fact sheet below shows it. The app opened this \
conversation with: "{WELCOME_BACK}"

Answer their questions about the plan and explain it. When something in their life changes, \
or they want to change a goal, or you see something worth changing, talk it through and then \
propose the change."""


def fact_sheet(state: dict, today: date) -> str:
    if not state["profile_confirmed"]:
        chat = chat_of(state)
        lines = [f"Today: {today.isoformat()}", "", "SETUP NOT FINISHED"]
        if chat["known"]:
            lines.append("Saved so far from this conversation:")
            lines += [f"- {LABELS.get(k, k)}: {_show(k, state['profile'][k])}"
                      for k in chat["known"] if k in PROFILE]
            lines += [f"- Goal: {g.name} ({g.kind}), {_goal_line(g)}, id {g.id}"
                      for g in store.goals_of(state)]
        else:
            lines.append("Nothing saved yet.")
        return "\n".join(lines)
    p = store.profile_of(state)
    goals = store.goals_of(state)
    goal_engine.sync(goals, p)
    plan = build(p)
    items = [goal_engine.assess(g, plan, today) for g in goals]
    sheet = explain.facts(plan, items, today)
    ids = [f"- {g.id}: {g.name} ({g.kind})" for g in goals]
    return sheet + "\n\nGOAL IDS, for change_goals and remove_goals\n" + "\n".join(ids or ["- none"])


STATUS = {"pending": "not answered yet", "accepted": "they accepted it, and it is saved",
          "declined": "they declined it; nothing from it was saved",
          "superseded": "they moved on without answering; nothing from it was saved",
          "undone": "they accepted it, then undid it; nothing from it is saved"}


def history(chat: dict) -> list[dict]:
    """The stored conversation as the model reads it: text only, proposals described."""
    out = []
    for m in chat["messages"]:
        if m.get("error"):
            continue
        text = m["content"]
        if prop := m.get("proposal"):
            text += (f"\n\n[Proposal card shown: {prop['summary']}. Changes: "
                     + "; ".join(prop["lines"]) + f". Status: {STATUS[prop['status']]}.]")
        out.append({"role": m["role"], "content": text.strip() or "(no text)"})
    return explain.clean(out)


def _tool_result(prop: dict) -> str:
    parts = ["The card is now on screen with Accept and Decline buttons. Nothing is saved "
             "until they accept.", "What it changes:"] + [f"- {x}" for x in prop["lines"]]
    if prop["effects"]:
        parts.append("Effect on their plan (worked out by the app):")
        parts += [f"- {e['label']}: " + (f"{e['before']} → " if e["before"] else "") + e["after"]
                  for e in prop["effects"]]
    if prop["goals_after"]:
        parts.append("Goals after the change:")
        parts += [f"- {g}" for g in prop["goals_after"]]
    parts.append("Now tell them briefly what you proposed and why, and ask them to accept it "
                 "or say what to change. Don't make another proposal in this reply.")
    return "\n".join(parts)


def _friendly(e: Exception) -> str:
    import anthropic
    if isinstance(e, anthropic.AuthenticationError):
        return "The AI isn't set up correctly: its API key was refused."
    if isinstance(e, anthropic.RateLimitError):
        return "The AI is busy right now. Please try again in a minute."
    if isinstance(e, anthropic.APIConnectionError):
        return "Couldn't reach the AI service. Check the connection and try again."
    if isinstance(e, anthropic.APIStatusError):
        return f"The AI service had a problem ({e.status_code}). Please try again later."
    logging.getLogger(__name__).exception("The adviser chat failed")
    return "Something went wrong while answering. Please try again."


def _stream(system: list, messages: list):
    """One model call. Returns a context manager streaming the reply."""
    import anthropic
    return anthropic.Anthropic().beta.messages.stream(
        model=explain.model(),
        max_tokens=8_000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",                  # if one model declines, another answers
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        system=system,
        cache_control={"type": "ephemeral"},  # each turn reuses the instructions and fact sheet
        tools=[TOOL],
        messages=messages,
    )


def respond(state: dict, text: str, today: date) -> Iterator[dict]:
    """Add their message, ask the model, and yield events as the reply arrives:
    {"type": "text", "text": ...} pieces and at most one {"type": "proposal", ...}.
    The reply is added to the conversation in `state`; the caller saves it."""
    chat = chat_of(state)
    for m in chat["messages"]:
        if (m.get("proposal") or {}).get("status") == "pending":
            m["proposal"]["status"] = "superseded"
    chat["messages"].append({"role": "user", "content": text})
    messages = history(chat)
    system = [{"type": "text", "text": ROLE},
              {"type": "text", "text": ONGOING if state["profile_confirmed"] else ONBOARDING},
              {"type": "text", "text": "FACT SHEET\n\n" + fact_sheet(state, today)}]
    reply = {"role": "assistant", "content": ""}
    try:
        for _ in range(MAX_TURNS):
            if reply["content"] and not reply["content"].endswith("\n"):
                reply["content"] += "\n\n"
                yield {"type": "text", "text": "\n\n"}
            try:
                with _stream(system, messages) as s:
                    for piece in s.text_stream:
                        reply["content"] += piece
                        yield {"type": "text", "text": piece}
                    final = s.get_final_message()
            except ValueError:        # tool input the SDK couldn't read at all; ask again
                continue
            uses = [b for b in final.content if b.type == "tool_use"]
            if final.stop_reason == "refusal":
                note = "Sorry, I can't help with that one. Try asking about your plan."
                reply["content"] += note
                yield {"type": "text", "text": note}
                break
            if not uses:
                if final.stop_reason == "max_tokens":
                    note = "\n\n(That answer was cut short. Ask me to carry on.)"
                    reply["content"] += note
                    yield {"type": "text", "text": note}
                break
            if final.stop_reason == "max_tokens":     # a cut-off tool input isn't safe to use
                note = "\n\n(I ran out of room writing that change. Ask me to try again.)"
                reply["content"] += note
                yield {"type": "text", "text": note}
                break
            messages.append({"role": "assistant", "content": final.content})
            results = []
            for use in uses:
                try:
                    if reply.get("proposal"):
                        raise EditError("You already made a proposal in this reply.")
                    prop = propose(state, use.input, today)
                    reply["proposal"] = prop
                    yield {"type": "proposal", "proposal": public(prop)}
                    results.append({"type": "tool_result", "tool_use_id": use.id,
                                    "content": _tool_result(prop)})
                except EditError as e:
                    results.append({"type": "tool_result", "tool_use_id": use.id,
                                    "content": f"Not shown: {e}", "is_error": True})
            messages.append({"role": "user", "content": results})
    except Exception as e:  # noqa: BLE001 - turned into a sentence for the person
        reply.update(content=_friendly(e), error=True)
        reply.pop("proposal", None)
        yield {"type": "error", "text": reply["content"]}
    finally:
        if reply["content"].strip() or reply.get("proposal"):
            chat["messages"].append(reply)
        chat["messages"] = chat["messages"][-MAX_STORED:]


def public(prop: dict | None) -> dict | None:
    """A proposal as the browser sees it (without the raw tool input)."""
    return prop and {k: v for k, v in prop.items() if k != "ask"}


def conversation(state: dict) -> list[dict]:
    return [{**m, "proposal": public(m.get("proposal"))} for m in chat_of(state)["messages"]]


def can_undo(state: dict) -> bool:
    last = chat_of(state).get("undo")
    return bool(last) and _fingerprint(state) == last["after"]


def clear(state: dict) -> None:
    """Start a new conversation. The plan itself is kept."""
    state["chat"] = {**empty(), "known": chat_of(state)["known"]}
