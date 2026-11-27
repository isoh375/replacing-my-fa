"""Replacing My FA: entry point. Run with `streamlit run app.py`."""

from datetime import date

import streamlit as st

from fa import goals as goal_engine
from fa import plan as planner
from fa import store
from views.common import auth_enabled, current_user, get_store, sign_out, signed_in


def gate(page: str, title: str, icon: str) -> None:
    """Show only this page. It shares the home page's address, so finishing lands on Home."""
    st.navigation([st.Page(page, title=title, icon=icon, default=True)], position="hidden").run()
    st.stop()


st.set_page_config(page_title="Replacing My FA", page_icon="🧾", layout="wide")

if auth_enabled() and not signed_in():
    gate("views/login.py", "Sign in", ":material/login:")

user = current_user()
if st.session_state.get("user") != user:      # first run, or a different account
    st.session_state["state"] = get_store().load(user)
    st.session_state["user"] = user
state = st.session_state["state"]

if auth_enabled():
    with st.sidebar:
        st.caption(f"Signed in as {signed_in()['email']}")
        if st.button("Sign out", icon=":material/logout:"):
            sign_out()

if not state["profile_confirmed"]:
    # Nothing else opens until the user has told the app about themselves.
    gate("views/onboarding.py", "Welcome", ":material/waving_hand:")

if notice := st.session_state.pop("chat_notice", None):    # e.g. a change accepted in the chat
    st.toast(notice, icon=":material/check:")

# Rebuild everything from the saved state on each run, so every page agrees.
profile = store.profile_of(state)
goals = store.goals_of(state)
goal_engine.sync(goals, profile)
store.set_goals(state, goals)

plan = planner.build(profile)
st.session_state["plan"] = plan
st.session_state["assessments"] = [goal_engine.assess(g, plan, date.today()) for g in goals]

pages = st.navigation({
    "Your money": [
        st.Page("views/adviser.py", title="Your adviser", icon=":material/forum:"),
        st.Page("views/dashboard.py", title="Home", icon=":material/home:", default=True),
        st.Page("views/goals.py", title="Goals", icon=":material/flag:"),
        st.Page("views/roadmap.py", title="Your plan", icon=":material/map:"),
        st.Page("views/spending.py", title="Spending", icon=":material/receipt_long:"),
        st.Page("views/tracker.py", title="Tracker", icon=":material/monitoring:"),
        st.Page("views/profile.py", title="Profile", icon=":material/person:"),
    ],
    "The working": [
        st.Page("views/protection.py", title="Protection", icon=":material/shield:"),
        st.Page("views/cpf_retirement.py", title="CPF and retirement", icon=":material/savings:"),
        st.Page("views/investing.py", title="Investing", icon=":material/trending_up:"),
        st.Page("views/schemes_news.py", title="Schemes and news", icon=":material/newspaper:"),
    ],
})
pages.run()
