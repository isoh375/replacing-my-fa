"""Helpers shared by the pages: saved state, the current plan, formatting, charts."""

from datetime import date

import plotly.graph_objects as go
import streamlit as st

from fa import accounts, store
from fa.goals import Assessment, Goal
from fa.plan import Plan

# Categorical palette in fixed order (blue, orange, aqua, yellow), plus chrome.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
BAND = "#cde2fb"
TRACK = "#e1e0d9"
INK, INK_2, MUTED, GRID, AXIS = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
SURFACE = "#fcfcfb"

DISCLAIMER = (
    "Replacing My FA is a student portfolio project for education only. It is not "
    "financial advice, and its author is not a licensed financial adviser. Figures are "
    "estimates built on the stated assumptions; check the official sources before acting."
)

STATUS = {   # status -> (badge colour, icon)
    "Achieved": ("green", ":material/check_circle:"),
    "On track": ("blue", ":material/trending_up:"),
    "Behind": ("orange", ":material/warning:"),
}


@st.cache_resource
def get_store():
    return store.open_store()


def auth_enabled() -> bool:
    """Accounts are on with FA_ACCOUNTS=1, in the environment or in .streamlit/secrets.toml."""
    try:
        if "FA_ACCOUNTS" in st.secrets:
            return str(st.secrets["FA_ACCOUNTS"]).strip().lower() in ("1", "true", "yes", "on")
    except Exception:       # no secrets file at all
        pass
    return accounts.enabled()


def signed_in() -> dict | None:
    """{"id": ..., "email": ...} for whoever signed in during this browser session."""
    return st.session_state.get("account")


def current_user() -> str:
    """The id plans are saved under: the signed-in account, or the one local user."""
    if not auth_enabled():
        return store.LOCAL_USER
    return signed_in()["id"]


def sign_out() -> None:
    st.session_state.clear()
    st.rerun()


def storage_note() -> str:
    where = get_store().where
    if where is None:
        return "Your data lives only in this browser session. Download it to keep it."
    if auth_enabled():
        return ("Your profile, goals and check-ins are saved to your account, which only you "
                "can open. You can download them or delete them at any time.")
    return "Your answers are saved on this computer only. Nothing is sent anywhere."


def state() -> dict:
    return st.session_state["state"]


def persist() -> None:
    get_store().save(current_user(), state())


def goals() -> list[Goal]:
    return store.goals_of(state())


def save_goals(items: list[Goal]) -> None:
    store.set_goals(state(), items)
    persist()


def plan() -> Plan:
    return st.session_state["plan"]


def assessments() -> list[Assessment]:
    return st.session_state["assessments"]


def today() -> date:
    return date.today()


def sgd(amount: float) -> str:
    return f"${amount:,.0f}"


def md(text: str) -> str:
    """Escape dollar signs so Streamlit doesn't read them as LaTeX."""
    return text.replace("$", "\\$")


def status_badge(status: str, container=st) -> None:
    colour, icon = STATUS[status]
    container.badge(status, icon=icon, color=colour)


def base_figure(height: int = 360, y_title: str = "", x_title: str = "") -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        font=dict(family='system-ui, -apple-system, "Segoe UI", sans-serif',
                  color=INK_2, size=13),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#ffffff", font_color=INK),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None),
    )
    fig.update_xaxes(title=x_title, showgrid=False, linecolor=AXIS,
                     tickfont_color=MUTED, title_font_color=MUTED)
    fig.update_yaxes(title=y_title, gridcolor=GRID, zeroline=False, tickprefix="$",
                     tickformat="~s", tickfont_color=MUTED, title_font_color=MUTED)
    return fig


def bullet_chart(labels: list, need: list, have: list, have_name: str = "You have") -> go.Figure:
    """Horizontal bars of what you have against what is needed, one row per item."""
    labels, need, have = labels[::-1], need[::-1], have[::-1]
    have = [min(h, n) if n else h for h, n in zip(have, need)]
    fig = base_figure(height=70 + 55 * len(labels))
    fig.add_trace(go.Bar(y=labels, x=need, orientation="h", name="Needed", marker_color=TRACK,
                         hovertemplate="Needed: $%{x:,.0f}<extra></extra>"))
    fig.add_trace(go.Bar(y=labels, x=have, orientation="h", name=have_name,
                         marker_color=SERIES[0], width=0.35,
                         hovertemplate=have_name + ": $%{x:,.0f}<extra></extra>"))
    fig.update_layout(barmode="overlay", hovermode="closest", bargap=0.35)
    fig.update_xaxes(tickprefix="$", tickformat="~s", showgrid=True, gridcolor=TRACK)
    fig.update_yaxes(tickprefix="", tickformat=None, showgrid=False, tickfont_color=INK)
    return fig


def show(fig: go.Figure):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
