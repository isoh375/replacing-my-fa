"""Replacing My FA as a web API, with the browser app in web/ served alongside.

Run locally with:  uvicorn api.main:app --reload
Interactive docs:  http://localhost:8000/docs
"""

import json
import time
from dataclasses import asdict
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from fa import accounts, advisor, edits, explain
from fa import constants as c
from fa import cpf
from fa import discovery as d
from fa import goals as goal_engine
from fa import news, store
from fa import spending as sp
from fa.invest import RISK_QUESTIONS
from fa.profile import ClientProfile

from . import auth, service
from .service import Context

WEB = Path(__file__).resolve().parent.parent / "web"
DISCLAIMER = ("Replacing My FA is a student portfolio project for education only. It is not "
              "financial advice, and its author is not a licensed financial adviser. Figures "
              "are estimates built on the stated assumptions; check the official sources "
              "before acting.")

app = FastAPI(title="Replacing My FA", version="1.0",
              description="Goals-first financial planning for Singapore. " + DISCLAIMER)
app.state.store = store.open_store()


def db():
    """Where plans and accounts are kept (swapped for a memory store in tests)."""
    return app.state.store


def today() -> date:
    return date.today()


def ctx(user: str = Depends(auth.current_user)) -> Context:
    return service.context(user, db().load(user), today())


def saved(c_: Context) -> Context:
    """Save the plan and rebuild everything from it."""
    db().save(c_.user, c_.state)
    return service.context(c_.user, c_.state, today())


def ready(c_: Context = Depends(ctx)) -> Context:
    if not c_.state["profile_confirmed"]:
        raise HTTPException(409, "Answer the questions first.")
    return c_


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.update({
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin",
        "X-Frame-Options": "DENY",
    })
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    else:   # the browser app: check for a newer version each time, so updates show at once
        response.headers["Cache-Control"] = "no-cache"
    return response


# ---- Account ----------------------------------------------------------------

@app.get("/api/config", tags=["account"])
def config():
    return {"accounts": accounts.enabled(), "ai": explain.enabled(), "as_of": c.AS_OF,
            "disclaimer": DISCLAIMER, "storage": db().where}


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=accounts.MAX_PASSWORD)


def _session(user: str) -> dict:
    return {"token": accounts.new_session(db(), user), "email": db().email_of(user)}


def _accounts_on():
    if not accounts.enabled():
        raise HTTPException(404, "Accounts are switched off; everything is saved on this computer.")


@app.post("/api/signup", tags=["account"])
def sign_up(body: Credentials):
    """Create an account and sign in. Returns a session token for the Authorization header."""
    _accounts_on()
    try:
        return _session(accounts.sign_up(db(), body.email, body.password))
    except accounts.AccountError as e:
        raise HTTPException(422, str(e))


@app.post("/api/signin", tags=["account"])
def sign_in(body: Credentials):
    _accounts_on()
    try:
        return _session(accounts.sign_in(db(), body.email, body.password))
    except accounts.AccountError as e:
        raise HTTPException(401, str(e))


@app.post("/api/signout", tags=["account"])
def sign_out(authorization: str | None = Header(default=None)):
    if token := auth.bearer(authorization):
        accounts.sign_out(db(), token)
    return {"ok": True}


@app.get("/api/me", tags=["account"])
def me(c_: Context = Depends(ctx)):
    return {"user": c_.user, "email": db().email_of(c_.user) if accounts.enabled() else None,
            "confirmed": c_.state["profile_confirmed"], "has_goals": bool(c_.goals)}


@app.get("/api/export", tags=["account"])
def export(c_: Context = Depends(ctx)):
    return c_.state


class Restore(BaseModel):
    profile: dict
    profile_confirmed: bool = True
    profile_updated: str | None = None
    goals: list[dict] = []
    snapshots: list[dict] = []


@app.post("/api/import", tags=["account"])
def restore(body: Restore, c_: Context = Depends(ctx)):
    fields = ClientProfile.__dataclass_fields__
    state = {**store.empty(), **body.model_dump()}
    state["profile"] = {**store.empty()["profile"],
                        **{k: v for k, v in body.profile.items() if k in fields}}
    try:
        store.goals_of(state)
        ClientProfile(**state["profile"])
    except TypeError:
        raise HTTPException(422, "That file is not a saved plan.")
    c_.state = state
    saved(c_)
    return {"ok": True}


@app.post("/api/sample", tags=["account"])
def sample(c_: Context = Depends(ctx)):
    c_.state = store.sample(today())
    saved(c_)
    return {"ok": True}


@app.delete("/api/me", tags=["account"])
def delete_me(user: str = Depends(auth.current_user)):
    """Delete the plan. With accounts on, the account and its sessions go too."""
    if accounts.enabled():
        db().delete_account(user)
    else:
        db().delete(user)
    return {"ok": True}


# ---- The interview ----------------------------------------------------------

@app.get("/api/interview", tags=["interview"])
def interview(c_: Context = Depends(ctx)):
    return {
        "steps": [{"title": t, "intro": i} for t, i in d.STEPS],
        "situations": d.SITUATIONS, "dependants": d.DEPENDANTS, "debt": d.DEBT,
        "events": d.EVENTS, "lifestyles": d.LIFESTYLES, "salary_bases": d.SALARY_BASES,
        "stages": [{"key": k, "label": s.label, "hint": s.hint, "focus": s.focus,
                    "events": list(s.events)} for k, s in d.STAGES.items()],
        "risk_questions": [{"question": q, "options": o} for q, o in RISK_QUESTIONS],
        "categories": [{"key": k, "label": v.label, "kind": v.kind, "help": v.help}
                       for k, v in sp.CATEGORIES.items()],
        "required": {str(k): v for k, v in d.REQUIRED.items()},
        "answers": d.initial_answers(c_.state["profile"], c_.state["profile_confirmed"]),
        "confirmed": c_.state["profile_confirmed"],
    }


class Answers(BaseModel):
    answers: dict


class Finish(Answers):
    chosen: list[int] = Field(description="Indexes of the drafted goals to keep")


def _drafts(c_: Context, answers: dict):
    for step in d.REQUIRED:
        if missing := d.missing(step, answers):
            raise HTTPException(422, "Please give " + ", ".join(missing) + ".")
    p = d.profile_from_answers(answers, c_.state["profile"])
    return p, d.goals_from_answers(answers, p, today())


@app.post("/api/interview/preview", tags=["interview"])
def preview(body: Answers, c_: Context = Depends(ctx)):
    p, drafts = _drafts(c_, body.answers)
    r = service.r
    stage = d.STAGES.get(p.life_stage)
    return {
        "stage": stage and {"label": stage.label, "focus": stage.focus},
        "profile": {"monthly_income": r(p.monthly_income), "take_home": r(cpf.take_home(p.age, p.monthly_income)),
                    "monthly_expenses": r(p.monthly_expenses),
                    "liquid_assets": r(p.liquid_assets), "cpf_total": r(p.cpf_total)},
        "goals": [{"index": i, "kind": g.kind, "name": g.name, "target": r(g.target),
                   "year": g.year, "why": g.details.get("why", ""), "details": g.details,
                   "updates": d.replaces(g, c_.goals)} for i, g in enumerate(drafts)],
    }


@app.get("/api/interview/cpf-estimate", tags=["interview"])
def cpf_estimate(age: int, monthly_income: float, annual_bonus: float = 0,
                 salary_basis: str = "gross", _: str = Depends(auth.current_user)):
    """Rough CPF balances for someone who doesn't know theirs."""
    if salary_basis == "net":
        monthly_income = cpf.gross_from_take_home(age, monthly_income)
    return {k: service.r(v) for k, v in d.estimate_cpf(age, monthly_income, annual_bonus).items()}


@app.post("/api/interview", tags=["interview"])
def finish(body: Finish, c_: Context = Depends(ctx)):
    _, drafts = _drafts(c_, body.answers)
    chosen = [g for i, g in enumerate(drafts) if i in set(body.chosen)]
    first_time = not c_.state["profile_confirmed"]
    d.apply_to_profile(body.answers, c_.state["profile"])
    c_.state["profile_confirmed"] = True
    c_.state["profile_updated"] = today().isoformat()
    goals, added, updated = d.merge(c_.goals, chosen)
    store.set_goals(c_.state, goals)
    store.record_snapshot(c_.state, today())
    saved(c_)
    return {"first_time": first_time, "added": added, "updated": updated}


# ---- Profile ----------------------------------------------------------------

@app.get("/api/profile", tags=["profile"])
def get_profile(c_: Context = Depends(ready)):
    return service.profile_json(c_)


@app.put("/api/profile", tags=["profile"])
def put_profile(changes: dict, c_: Context = Depends(ready)):
    """Change any profile fields. Unknown fields are refused. With salary_basis "net",
    monthly_income and partner_income are read as take-home pay and stored before CPF."""
    try:
        c_.state["profile"] = edits.changed_profile(c_.state["profile"], changes)
    except edits.EditError as e:
        raise HTTPException(422, str(e))
    c_.state["profile_updated"] = today().isoformat()
    return service.profile_json(saved(c_))


# ---- Home, goals and plan -----------------------------------------------------

@app.get("/api/overview", tags=["plan"])
def overview(c_: Context = Depends(ready)):
    return service.overview(c_)


@app.get("/api/goal-kinds", tags=["plan"])
def goal_kinds(c_: Context = Depends(ready)):
    have = {g.kind for g in c_.goals}
    return [{"kind": k, "label": label, "available": not (k in goal_engine.ONE_ONLY and k in have)}
            for k, (label, _) in goal_engine.KINDS.items()]


class NewGoal(BaseModel):
    kind: str


@app.post("/api/goals", tags=["plan"])
def add_goal(body: NewGoal, c_: Context = Depends(ready)):
    if body.kind not in goal_engine.KINDS:
        raise HTTPException(422, "Unknown kind of goal.")
    try:
        goal = edits.new_goal(body.kind, c_.profile, today(), c_.goals)
    except edits.EditError as e:
        raise HTTPException(409, str(e))
    store.set_goals(c_.state, c_.goals + [goal])
    return service.overview(saved(c_))


class GoalChange(BaseModel):
    name: str | None = Field(None, max_length=80)
    target: float | None = Field(None, ge=0, le=10_000_000)
    year: int | None = None
    saved: float | None = Field(None, ge=0, le=10_000_000)
    monthly: float | None = Field(None, ge=0, le=1_000_000)
    retire_age: int | None = Field(None, ge=19, le=80)
    income: float | None = Field(None, ge=0, le=100_000)
    price: float | None = Field(None, ge=0, le=10_000_000)
    renovation: float | None = Field(None, ge=0, le=1_000_000)


@app.put("/api/goals/{goal_id}", tags=["plan"])
def change_goal(goal_id: str, body: GoalChange, c_: Context = Depends(ready)):
    goal = next((g for g in c_.goals if g.id == goal_id), None)
    if not goal:
        raise HTTPException(404, "No such goal.")
    edits.change_goal(goal, body.model_dump(exclude_none=True), c_.profile, today())
    store.set_goals(c_.state, c_.goals)
    return service.overview(saved(c_))


@app.delete("/api/goals/{goal_id}", tags=["plan"])
def remove_goal(goal_id: str, c_: Context = Depends(ready)):
    store.set_goals(c_.state, [g for g in c_.goals if g.id != goal_id])
    return service.overview(saved(c_))


# ---- Spending ---------------------------------------------------------------

@app.get("/api/spending", tags=["spending"])
def get_spending(c_: Context = Depends(ready)):
    return service.spending_json(c_)


class Spending(BaseModel):
    amounts: dict[str, float]


@app.put("/api/spending", tags=["spending"])
def put_spending(body: Spending, c_: Context = Depends(ready)):
    amounts = sp.clean({k: min(v, 1_000_000) for k, v in body.amounts.items()})
    c_.state["profile"]["spending"] = amounts
    if amounts:
        c_.state["profile"]["monthly_expenses"] = sum(amounts.values())
    return service.spending_json(saved(c_))


class Cuts(BaseModel):
    cuts: dict[str, float]


@app.post("/api/spending/what-if", tags=["spending"])
def spending_what_if(body: Cuts, c_: Context = Depends(ready)):
    return service.what_if(c_, body.cuts)


# ---- Tracker ----------------------------------------------------------------

@app.get("/api/tracker", tags=["tracker"])
def get_tracker(c_: Context = Depends(ready)):
    return service.tracker(c_)


class CheckIn(BaseModel):
    when: date
    cash_savings: float = Field(ge=0)
    investments: float = Field(ge=0)
    debts: float = Field(ge=0)
    cpf_oa: float = Field(ge=0)
    cpf_sa: float = Field(ge=0)
    cpf_ma: float = Field(ge=0)
    goals: dict[str, float] = {}


MANUAL = {"home", "wedding", "education", "debt", "purchase", "wealth"}


@app.post("/api/checkins", tags=["tracker"])
def check_in(body: CheckIn, c_: Context = Depends(ready)):
    if body.when > today():
        raise HTTPException(422, "A check-in can't be in the future.")
    c_.state["profile"].update(body.model_dump(exclude={"when", "goals"}))
    for g in c_.goals:
        if g.kind in MANUAL and g.id in body.goals:
            g.saved = max(0.0, body.goals[g.id])
    store.set_goals(c_.state, c_.goals)
    store.record_snapshot(c_.state, body.when)
    return service.tracker(saved(c_))


# ---- The working ------------------------------------------------------------

@app.get("/api/cpf", tags=["the working"])
def get_cpf(c_: Context = Depends(ready)):
    return service.cpf_json(c_)


@app.get("/api/protection", tags=["the working"])
def get_protection(c_: Context = Depends(ready)):
    return service.protection_json(c_)


@app.get("/api/investing", tags=["the working"])
def get_investing(c_: Context = Depends(ready)):
    return service.investing_json(c_)


@app.get("/api/schemes", tags=["the working"])
def get_schemes(c_: Context = Depends(ready)):
    return service.schemes_json(c_)


_news: dict[str, tuple[float, list]] = {}


@app.get("/api/news", tags=["the working"])
def get_news(c_: Context = Depends(ready)):
    """Headlines from the past 30 days for each matched scheme. Only scheme names are sent."""
    out = []
    for s, _ in c_.plan.matches:
        cached = _news.get(s.name)
        if not cached or time.time() - cached[0] > 3600:
            cached = (time.time(), [asdict(h) for h in news.fetch(s.name, s.news_query)])
            _news[s.name] = cached
        if cached[1]:
            out.append({"scheme": s.name, "headlines": cached[1]})
    return out


# ---- The adviser chat ------------------------------------------------------------

def chat_json(c_: Context) -> dict:
    setting_up = not c_.state["profile_confirmed"]
    return {"enabled": explain.enabled(), "setting_up": setting_up,
            "greeting": advisor.GREETING if setting_up else advisor.WELCOME_BACK,
            "suggestions": [] if setting_up else advisor.SUGGESTIONS,
            "messages": advisor.conversation(c_.state), "can_undo": advisor.can_undo(c_.state),
            "max_chars": explain.MAX_CHARS}


@app.get("/api/chat", tags=["chat"])
def get_chat(c_: Context = Depends(ctx)):
    """The conversation so far. Works before setup, since the chat is how setup can happen."""
    return chat_json(c_)


class Say(BaseModel):
    message: str = Field(min_length=1, max_length=explain.MAX_CHARS)


@app.post("/api/chat", tags=["chat"])
def say(body: Say, c_: Context = Depends(ctx)):
    """Send a message. The reply streams back as JSON lines: {"type": "text", "text"},
    {"type": "proposal", "proposal"} and {"type": "error", "text"}. A proposal changes
    nothing until it is accepted. The model sees the plan's figures, never the email."""
    if not explain.enabled():
        raise HTTPException(503, "The adviser is switched off: set ANTHROPIC_API_KEY to turn it on.")
    if not body.message.strip():
        raise HTTPException(422, "Please write a message.")
    if not explain.allowance.take(c_.user):
        raise HTTPException(429, "That's today's limit of messages. Please come back tomorrow.")
    state, user = c_.state, c_.user

    def events():
        try:
            for event in advisor.respond(state, body.message.strip(), today()):
                yield json.dumps(event) + "\n"
        finally:      # keep any edits made on other pages meanwhile; add only the conversation
            latest = db().load(user)
            latest["chat"] = state["chat"]
            db().save(user, latest)

    return StreamingResponse(events(), media_type="application/x-ndjson")


def _decided(c_: Context, action) -> dict:
    try:
        prop = action()
    except edits.EditError as e:
        raise HTTPException(409, str(e))
    c_ = saved(c_)
    return {"proposal": advisor.public(prop), **chat_json(c_)}


@app.post("/api/chat/proposals/{pid}/accept", tags=["chat"])
def accept_proposal(pid: str, c_: Context = Depends(ctx)):
    """Save a proposed change, checked again against the plan as it is now."""
    return _decided(c_, lambda: advisor.accept(c_.state, pid, today()))


@app.post("/api/chat/proposals/{pid}/decline", tags=["chat"])
def decline_proposal(pid: str, c_: Context = Depends(ctx)):
    return _decided(c_, lambda: advisor.decline(c_.state, pid))


@app.post("/api/chat/undo", tags=["chat"])
def undo_proposal(c_: Context = Depends(ctx)):
    """Put the plan back as it was before the last accepted proposal."""
    return _decided(c_, lambda: advisor.undo(c_.state))


@app.delete("/api/chat", tags=["chat"])
def clear_chat(c_: Context = Depends(ctx)):
    """Start a new conversation. The plan is kept."""
    advisor.clear(c_.state)
    return chat_json(saved(c_))


# ---- The browser app ----------------------------------------------------------

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB / "index.html")


app.mount("/", StaticFiles(directory=WEB), name="web")
