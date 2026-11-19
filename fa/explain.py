"""Plain-English explanations of a plan, written by Claude from the app's own figures.

The calculators stay the source of truth. Every figure the model may use is
worked out by the `fa` package and handed to it as a fact sheet (`facts`), and
the instructions tell it to use only those figures, to say when something
isn't covered, and not to recommend specific products. So it explains the
plan; it doesn't make a new one.

Switched on by setting ANTHROPIC_API_KEY. Without it, the app works as before
and the Ask page says the feature is off. FA_AI_MODEL changes the model, and
FA_AI_DAILY_LIMIT caps how many questions each person can ask a day.

What is sent: the fact sheet (age, money figures, goals with their names and
the answers they came from, and the app's results) and the conversation.
Email addresses and account ids are never sent.
"""

import os
import threading
from datetime import date
from typing import Iterator

from . import constants as c
from . import goals as goal_engine
from . import spending as sp
from .plan import Plan, todo

MODEL = "claude-opus-5-5"
MAX_MESSAGES = 30
MAX_CHARS = 4_000

SUGGESTIONS = [
    "Explain my plan in plain English.",
    "Which goal should I fund first, and why?",
    "Am I on track for retirement? What would change that?",
    "Where could my spending give me the most room?",
]

SYSTEM = f"""You are the explainer inside Replacing My FA, a goals-first financial planning \
app for people in Singapore. The app has already done the planning. Your job is to explain \
this person's plan in plain English, the way a good, honest financial adviser would across \
the table, and to answer their follow-up questions about it.

How to answer:
- Use only the figures in the fact sheet below. Never invent a figure, rate or rule. If a \
question needs something the fact sheet doesn't have, say so plainly and, where it helps, \
name the app page that covers it (Home, Goals, Your plan, Spending, Tracker, Profile, \
Protection, CPF and retirement, Investing, Schemes and news).
- You may do simple arithmetic on the figures (differences, monthly to yearly). Show it \
briefly, and keep the app's own results as they are: don't recompute projections, \
simulations or CPF figures.
- Explain why, not just what: what each number means for them and what would move it.
- Don't recommend specific products, funds, insurers or banks. Talk about kinds of things \
(term cover, a low-cost index fund, a high-yield savings account) as the app does.
- Write for someone with no finance background. Short paragraphs or a short list, in \
Singapore dollars written like $1,200. Aim for under 250 words unless they ask for more.
- If they ask about something unrelated to their finances or this plan, say briefly that \
you can only help with their plan.
- The app is a student portfolio project, not licensed financial advice. Say so once if \
they ask what to buy or whether to act on something, not in every answer.

The fact sheet's figures were worked out on {c.AS_OF} rules; amounts are monthly unless \
it says otherwise, and goal targets are in today's dollars."""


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
        if len(text) > MAX_CHARS:
            raise ValueError(f"Please keep each question under {MAX_CHARS:,} characters.")
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + text
        else:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        raise ValueError("Please ask a question.")
    return out


def ask(fact_sheet: str, messages: list[dict]) -> Iterator[str]:
    """Stream the answer as text. Problems come back as a sentence, never an exception."""
    import anthropic

    try:
        client = anthropic.Anthropic()
        with client.beta.messages.stream(
            model=model(),
            max_tokens=8_000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                  # if one model declines, another answers
            output_config={"effort": "medium"},
            system=[{"type": "text", "text": SYSTEM},
                    {"type": "text", "text": "FACT SHEET\n\n" + fact_sheet}],
            cache_control={"type": "ephemeral"},  # follow-up questions reuse the fact sheet
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                yield text
            final = stream.get_final_message()
        if final.stop_reason == "refusal":
            yield "\n\nSorry, I can't help with that one. Try asking about your plan."
        elif final.stop_reason == "max_tokens":
            yield "\n\n(That answer was cut short. Ask me to carry on.)"
    except anthropic.AuthenticationError:
        yield "The AI isn't set up correctly: its API key was refused."
    except anthropic.RateLimitError:
        yield "The AI is busy right now. Please try again in a minute."
    except anthropic.APIConnectionError:
        yield "Couldn't reach the AI service. Check the connection and try again."
    except anthropic.APIStatusError as e:
        yield f"The AI service had a problem ({e.status_code}). Please try again later."
