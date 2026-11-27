"""Each user's saved state: profile, goals and monthly check-ins.

State is a plain dict, stored as JSON in one database row per user. Where it
is stored depends on the environment:

    DATABASE_URL=postgresql://user:pass@host:5432/db   a shared Postgres database
    (not set)                                          data/app.db, SQLite on this computer
    FA_NO_DISK=1                                       memory only, nothing written anywhere

Set FA_ENCRYPTION_KEY to a Fernet key (see README) to encrypt each plan before
it is written, so the database never holds anyone's finances in plain text.

The same database also holds accounts (email and a scrypt hash of the password)
and sign-in sessions (a SHA-256 hash of each session token). The rules for
those live in fa/accounts.py; this module only stores them.
"""

import json
import os
import sqlite3
import threading
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from .goals import Goal, default_goal, sync
from .profile import ClientProfile

ROOT = Path(__file__).resolve().parent.parent
LOCAL_DB = ROOT / "data" / "app.db"
LEGACY_PATH = ROOT / "data" / "my_plan.json"   # where single-user versions saved the plan
LOCAL_USER = "local"                           # the one user when accounts are switched off


def empty() -> dict:
    return {"profile": asdict(ClientProfile()), "profile_confirmed": False,
            "profile_updated": None, "goals": [], "snapshots": [],
            "chat": {"messages": [], "known": [], "undo": None}}


def _complete(data: dict) -> dict:
    return {**empty(), **data}


class _Cipher:
    """Optional encryption of each saved plan. Rows written without a key stay readable."""
    PREFIX = "enc:"

    def __init__(self, key: str | None):
        self.fernet = None
        if key:
            from cryptography.fernet import Fernet
            self.fernet = Fernet(key.encode())

    def seal(self, text: str) -> str:
        if not self.fernet:
            return text
        return self.PREFIX + self.fernet.encrypt(text.encode()).decode()

    def open(self, text: str) -> str:
        if not text.startswith(self.PREFIX):
            return text
        if not self.fernet:
            raise RuntimeError("This plan is encrypted; set FA_ENCRYPTION_KEY to read it.")
        return self.fernet.decrypt(text[len(self.PREFIX):].encode()).decode()


class MemoryStore:
    """Keeps plans in this process only. Used for demos and tests."""
    where = None

    def __init__(self):
        self._plans: dict[str, str] = {}
        self._users: dict[str, tuple[str, str]] = {}      # email -> (user id, password hash)
        self._sessions: dict[str, tuple[str, str]] = {}   # token hash -> (user id, expiry)

    def load(self, user: str) -> dict:
        return _complete(json.loads(self._plans[user])) if user in self._plans else empty()

    def save(self, user: str, state: dict) -> None:
        self._plans[user] = json.dumps(state)

    def delete(self, user: str) -> None:
        self._plans.pop(user, None)

    def add_user(self, user: str, email: str, password_hash: str) -> bool:
        if email in self._users:
            return False
        self._users[email] = (user, password_hash)
        return True

    def user_by_email(self, email: str) -> tuple[str, str] | None:
        return self._users.get(email)

    def email_of(self, user: str) -> str | None:
        return next((e for e, (u, _) in self._users.items() if u == user), None)

    def add_session(self, token_hash: str, user: str, expires: str) -> None:
        self._sessions[token_hash] = (user, expires)

    def session(self, token_hash: str) -> tuple[str, str] | None:
        return self._sessions.get(token_hash)

    def drop_session(self, token_hash: str) -> None:
        self._sessions.pop(token_hash, None)

    def delete_account(self, user: str) -> None:
        self.delete(user)
        self._users = {e: v for e, v in self._users.items() if v[0] != user}
        self._sessions = {t: v for t, v in self._sessions.items() if v[0] != user}


class SqlStore:
    """One row per user in a `plans` table, in SQLite or Postgres."""

    def __init__(self, url: str, key: str | None = None):
        self.raw = url
        self.url = urlparse(url)
        self.postgres = self.url.scheme.startswith("postgres")
        self.mark = "%s" if self.postgres else "?"
        self.cipher = _Cipher(key)
        self.where = "a database" if self.postgres else "this computer"
        self._lock = threading.Lock()
        with self._connect() as db:
            cur = db.cursor()
            cur.execute("CREATE TABLE IF NOT EXISTS plans (user_id TEXT PRIMARY KEY, "
                        "data TEXT NOT NULL, updated_at TEXT NOT NULL)")
            cur.execute("CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, "
                        "email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, "
                        "created_at TEXT NOT NULL)")
            cur.execute("CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, "
                        "user_id TEXT NOT NULL, expires_at TEXT NOT NULL)")

    def _connect(self):
        if self.postgres:
            import pg8000.dbapi
            u = self.url
            return _Closing(pg8000.dbapi.connect(
                user=unquote(u.username or ""), password=unquote(u.password or ""),
                host=u.hostname or "localhost", port=u.port or 5432,
                database=u.path.lstrip("/") or "postgres", ssl_context=ssl_context(self.raw)))
        path = Path(self.raw.removeprefix("sqlite:///"))   # sqlite:///C:/x or sqlite:////abs/x
        path.parent.mkdir(parents=True, exist_ok=True)
        return _Closing(sqlite3.connect(path))

    def _run(self, sql: str, args: tuple = ()):
        sql = sql.replace("?", self.mark)
        with self._lock, self._connect() as db:
            cur = db.cursor()
            cur.execute(sql, args)
            return cur.fetchone() if cur.description else None

    def load(self, user: str) -> dict:
        row = self._run("SELECT data FROM plans WHERE user_id = ?", (user,))
        if row:
            return _complete(json.loads(self.cipher.open(row[0])))
        if user == LOCAL_USER and not self.postgres and LEGACY_PATH.exists():
            try:      # carry over a plan saved by an earlier version; the file is left alone
                state = _complete(json.loads(LEGACY_PATH.read_text(encoding="utf-8")))
                self.save(user, state)
                return state
            except (OSError, ValueError):
                pass
        return empty()

    def save(self, user: str, state: dict) -> None:
        self._run(
            "INSERT INTO plans (user_id, data, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT (user_id) DO UPDATE SET data = excluded.data, "
            "updated_at = excluded.updated_at",
            (user, self.cipher.seal(json.dumps(state)), _now()))

    def delete(self, user: str) -> None:
        if user == LOCAL_USER:     # keep an empty row so the old file isn't imported again
            self.save(user, empty())
        else:
            self._run("DELETE FROM plans WHERE user_id = ?", (user,))

    def add_user(self, user: str, email: str, password_hash: str) -> bool:
        """False if the email already has an account."""
        if self.user_by_email(email):
            return False
        try:
            self._run("INSERT INTO users (id, email, password, created_at) VALUES (?, ?, ?, ?)",
                      (user, email, password_hash, _now()))
        except Exception as e:      # a sign-up for the same email at the same moment
            if type(e).__name__ == "IntegrityError":
                return False
            raise
        return True

    def user_by_email(self, email: str) -> tuple[str, str] | None:
        row = self._run("SELECT id, password FROM users WHERE email = ?", (email,))
        return (row[0], row[1]) if row else None

    def email_of(self, user: str) -> str | None:
        row = self._run("SELECT email FROM users WHERE id = ?", (user,))
        return row[0] if row else None

    def add_session(self, token_hash: str, user: str, expires: str) -> None:
        self._run("INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
                  (token_hash, user, expires))

    def session(self, token_hash: str) -> tuple[str, str] | None:
        row = self._run("SELECT user_id, expires_at FROM sessions WHERE token = ?", (token_hash,))
        return (row[0], row[1]) if row else None

    def drop_session(self, token_hash: str) -> None:
        self._run("DELETE FROM sessions WHERE token = ?", (token_hash,))

    def delete_account(self, user: str) -> None:
        """The plan, every session and the account itself."""
        self.delete(user)
        self._run("DELETE FROM sessions WHERE user_id = ?", (user,))
        self._run("DELETE FROM users WHERE id = ?", (user,))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ssl_context(url: str):
    """Encryption for a Postgres connection, following libpq's `sslmode` names:
    disable, require (encrypt, the default for remote hosts) or verify-full."""
    import ssl
    from urllib.parse import parse_qs
    parsed = urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1", None)
    mode = parse_qs(parsed.query).get("sslmode", ["disable" if local else "require"])[0]
    if mode == "disable":
        return None
    context = ssl.create_default_context()
    if mode != "verify-full":
        # Hosted databases such as Supabase sign with their own CA; like libpq's
        # "require", encrypt the connection without checking the certificate chain.
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


class _Closing:
    """Commit on success, roll back on error, always close."""

    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, kind, *_):
        try:
            (self.conn.rollback if kind else self.conn.commit)()
        finally:
            self.conn.close()


def open_store(url: str | None = None):
    """The store this environment asks for (see the module docstring)."""
    if os.environ.get("FA_NO_DISK") == "1":
        return MemoryStore()
    url = url or os.environ.get("DATABASE_URL") or f"sqlite:///{LOCAL_DB.as_posix()}"
    return SqlStore(url, os.environ.get("FA_ENCRYPTION_KEY"))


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
    p = ClientProfile(age=28, married=True, life_stage="settling",
                      partner_income=4_000, monthly_income=4_800,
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
