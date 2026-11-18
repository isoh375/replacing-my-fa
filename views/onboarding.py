"""The first thing a new user sees. The rest of the app opens once this is done."""

import streamlit as st

from fa import store
from views import interview
from views.common import DISCLAIMER, persist, today

st.title("Replacing My FA")

if "interview" in st.session_state:
    st.markdown("Answer these once and every page is filled in for you. You can view and "
                "change any of it afterwards.")
    interview.run([])
    st.stop()

st.markdown(
    "A financial adviser starts by getting to know you: your situation, your money and "
    "what you want from life. So does this app, except it shows its working and earns "
    "no commission."
)
a, b, c = st.columns(3)
with a.container(border=True):
    st.markdown("**1. Tell it about you**")
    st.markdown("About ten minutes of questions on your situation, your money and your "
                "plans. You don't need a list of goals; the app works them out with you.")
with b.container(border=True):
    st.markdown("**2. See your plan**")
    st.markdown("For each goal: what it costs, how much to put aside each month, where "
                "to keep the money, and which schemes help. Plus where you could spend less.")
with c.container(border=True):
    st.markdown("**3. Keep it up to date**")
    st.markdown("Everything you entered can be viewed and changed later. Check in once "
                "a month to track your net worth and your goals.")

st.markdown("**Have these to hand if you can:** your payslip, your bank app's spending "
            "summary, and the CPF app. Rough figures are fine.")

left, right, _ = st.columns([1, 1.4, 2])
if left.button("Get started", type="primary", icon=":material/arrow_forward:"):
    interview.start()
    st.rerun()
if right.button("Explore with a sample client"):
    st.session_state["state"] = store.sample(today())
    persist()
    st.rerun()

if store.disk_enabled():
    st.caption("Your answers are saved on this computer only. Nothing is sent anywhere.")
else:
    st.caption("Your answers stay in this browser session. You can download them from the "
               "Profile page to keep them.")
st.caption(DISCLAIMER)
