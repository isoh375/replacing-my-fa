"""What the AI is told about a plan, and the switches that control it.

The calculators stay the source of truth. Every figure the model may use is
worked out by the `fa` package and handed to it as a fact sheet (`facts`).
The adviser chat that uses it is in fa/advisor.py.

Switched on by setting ANTHROPIC_API_KEY. Without it, the app works as before:
the guided questions set up the plan and the chat says it is off. FA_AI_MODEL
changes the model, and FA_AI_DAILY_LIMIT caps how many messages each person can
send a day.

What is sent: the fact sheet (age, money figures, goals with their names and
the answers they came from, and the app's results) and the conversation.
Email addresses and account ids are never sent.
"""

import os
import threading
from datetime import date

from . import constants as c
from . import goals as goal_engine
from . import spending as sp
from .plan import Plan, todo

MODEL = "claude-opus-5-5"
MAX_MESSAGES = 30
MAX_CHARS = 4_000


def enabled() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def model() -> str:
    return os.environ.get("FA_AI_MODEL") or MODEL


# ---- The fact sheet -----------------------------------------------------------

def _m(x: float) -> str:
    return f"${x:,.0f}"


def _pct(x: float) -> str:
    return f"{x:.0%}"


def facts(plan: Plan, assessments: list, today: date) -> str:
    """Everything the model may use, as a short plain-text sheet."""
    p, pl = plan.profile, plan
    lines = [f"Today: {today.isoformat()}", "", "ABOUT THEM"]
    lines.append(f"- Age {p.age}; {'Singapore citizen' if p.citizen else 'not a citizen'}; "
                 f"{'married' if p.married else 'single'}; {p.dependants} dependant(s)"
                 + (f" needing support for {p.years_of_support} years" if p.dependants else ""))
    lines.append(f"- {'Owns property' if p.owns_property else 'Does not own property'}"
                 + ("; first-time buyer" if p.first_timer and not p.owns_property else ""))
    from .discovery import STAGES
    if p.life_stage in STAGES:
        stage = STAGES[p.life_stage]
        lines.append(f"- Stage of life (their own choice): {stage.label}. What the app says to "
                     f"focus on at this stage: {stage.focus}")

    lines += ["", "MONEY EACH MONTH",
              f"- Gross salary {_m(p.monthly_income)}; take-home after employee CPF "
              f"{_m(pl.take_home)}; annual bonus {_m(p.annual_bonus)}",
              f"- Partner's income {_m(p.partner_income)}" if p.married else "- No partner income",
              f"- Spending {_m(p.monthly_expenses)}; left over {_m(pl.take_home - p.monthly_expenses)}"]
    amounts = sp.clean(p.spending)
    if amounts:
        b = sp.breakdown(amounts, pl.take_home)
        lines.append("- By category: " + "; ".join(
            f"{sp.CATEGORIES[k].label} {_m(v)} ({sp.CATEGORIES[k].kind})"
            for k, v in sorted(amounts.items(), key=lambda kv: -kv[1])))
        ch = b.checks
        lines.append(f"- 50/30/20 check on take-home: needs {_pct(ch['needs'][0])} (guide "
                     f"{_pct(sp.GUIDE['needs'])} or less), wants {_pct(ch['wants'][0])} (guide "
                     f"{_pct(sp.GUIDE['wants'])} or less), left to save {_pct(ch['saving'][0])} "
                     f"(guide {_pct(sp.GUIDE['saving'])} or more)")
        for k, why in sp.flags(amounts, p):
            lines.append(f"- Flag on {sp.CATEGORIES[k].label}: {why}")

    lines += ["", "WHAT THEY HAVE",
              f"- Cash {_m(p.cash_savings)}; investments {_m(p.investments)}; debts {_m(p.debts)}",
              f"- CPF: Ordinary {_m(p.cpf_oa)}, Special {_m(p.cpf_sa)}, MediSave {_m(p.cpf_ma)}",
              f"- Net worth including CPF {_m(pl.net_worth)}"]

    money = goal_engine.budget(assessments, pl.take_home, p.monthly_expenses)
    lines += ["", "GOALS (in the order the app funds them)"]
    if not assessments:
        lines.append("- No goals yet")
    for a in assessments:
        g = a.goal
        when = f"by {g.year}" if g.year else ""
        line = (f"- {g.name} ({goal_engine.KINDS[g.kind][0]}): target {_m(a.target)} {when}; "
                f"saved {_m(a.saved)} ({_pct(a.progress)}); status {a.status}; "
                f"needs {_m(a.required_monthly)}/month, gets {_m(a.monthly)}/month")
        if a.auto_monthly:
            line += f" (of which {_m(a.auto_monthly)} arrives automatically from CPF)"
        line += f"; keep it in: {a.vehicle}"
        if a.finish_year:
            line += f"; at this pace it is reached in {a.finish_year}"
        if a.pace:
            line += f"; {a.pace}"
        if why := g.details.get("why"):
            line += f"; came from their answer: {why}"
        lines.append(line)
    lines.append(f"- Affordability: left over each month {_m(money['surplus'])}; goals still "
                 f"need {_m(money['needed'])}/month from their pocket; they have committed "
                 f"{_m(money['committed'])}/month; "
                 + ("they can afford all goals at once" if money["affordable"]
                    else "they cannot afford all goals at once, so fund them in order"))

    lines += ["", "SAFETY NET",
              f"- {pl.emergency.name}: need {_m(pl.emergency.need)}, have {_m(pl.emergency.have)} "
              f"({pl.emergency.basis})"]
    for gap in pl.gaps:
        lines.append(f"- {gap.name}: need {_m(gap.need)}, have {_m(gap.have)}, "
                     f"gap {_m(gap.gap)} ({gap.basis})")
    lines.append(f"- {'Has' if p.has_shield_plan else 'Has no'} Integrated Shield plan")

    con = pl.contribution
    lines += ["", "CPF AND RETIREMENT",
              f"- CPF contributions this year {_m(con.total)} (employer and employee)",
              f"- Retirement Account at 65 (projected) {_m(pl.ra_at_65)}; CPF LIFE payout from "
              f"{c.CPF_LIFE_START_AGE} about {_m(pl.cpf_life_today)}/month in today's dollars",
              f"- Wants to stop work at {p.retire_age} on {_m(p.retirement_income)}/month in "
              f"today's dollars, with money lasting to {c.PLANNING_AGE}",
              f"- Investment pot needed at retirement {_m(pl.target)}",
              f"- Investing {_m(p.monthly_investment)}/month now; {_m(pl.required_monthly)}/month "
              f"gives a 3-in-4 chance; chance of reaching the target at the current rate "
              f"{_pct(pl.success_probability)} (from 2,000 simulated markets)",
              f"- Risk profile {pl.risk_label}; model portfolio "
              + ", ".join(f"{k} {_pct(v)}" for k, v in pl.portfolio.weights.items())
              + f"; expected return {pl.portfolio.expected_return:.1%} a year before fees"
              + ("; equity capped because retirement is close" if pl.equity_capped else ""),
              f"- Fees: {c.LOW_COST_FEE:.1%} a year for low-cost funds against "
              f"{c.TYPICAL_ADVISED_FEE:.1%} typical for adviser-sold products",
              f"- Inflation assumed {c.INFLATION:.0%} a year"]

    lines += ["", "SCHEMES THAT MAY APPLY"]
    lines += [f"- {s.name}: {m.why}" for s, m in pl.matches] or ["- None matched"]

    if assessments:
        lines += ["", "THE APP'S TO-DO LIST, IN ORDER"]
        lines += [f"{i}. {x.title}: {x.detail}" for i, x in enumerate(todo(pl, assessments), 1)]
    return "\n".join(lines)


# ---- Asking -------------------------------------------------------------------

class _Allowance:
    """Questions asked per person per day, kept in memory for this process."""

    def __init__(self):
        self.used: dict[tuple[str, str], int] = {}
        self.lock = threading.Lock()

    def take(self, user: str) -> bool:
        limit = int(os.environ.get("FA_AI_DAILY_LIMIT", "40"))
        key = (user, date.today().isoformat())
        with self.lock:
            if self.used.get(key, 0) >= limit:
                return False
            self.used = {k: v for k, v in self.used.items() if k[1] == key[1]}
            self.used[key] = self.used.get(key, 0) + 1
            return True


allowance = _Allowance()


def clean(messages: list) -> list[dict]:
    """The conversation as the API wants it, or ValueError with a message to show."""
    out = []
    for m in messages[-MAX_MESSAGES:]:
        role, text = m.get("role"), str(m.get("content") or "").strip()
        if role not in ("user", "assistant") or not text:
            continue
        if role == "user" and len(text) > MAX_CHARS:
            raise ValueError(f"Please keep each message under {MAX_CHARS:,} characters.")
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + text
        else:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        raise ValueError("Please ask a question.")
    return out
