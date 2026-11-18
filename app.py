"""Replacing My FA: entry point. Run with `streamlit run app.py`."""

from datetime import date

import streamlit as st

from fa import goals as goal_engine
from fa import plan as planner
from fa import store

st.set_page_config(page_title="Replacing My FA", page_icon="🧾", layout="wide")

if "state" not in st.session_state:
    st.session_state["state"] = store.load()
state = st.session_state["state"]

if not state["profile_confirmed"]:
    # Nothing else opens until the user has told the app about themselves. The
    # welcome page shares the home page's address, so finishing lands on Home.
    st.navigation([st.Page("views/onboarding.py", title="Welcome", icon=":material/waving_hand:",
                           default=True)], position="hidden").run()
    st.stop()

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
