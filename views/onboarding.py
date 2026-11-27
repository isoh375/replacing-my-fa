"""The first thing a new user sees. The rest of the app opens once this is done."""

import streamlit as st

from fa import explain, store
from views import chat, interview
from views.common import DISCLAIMER, persist, storage_note, today

st.title("Replacing My FA")

if "interview" in st.session_state:
    st.markdown("Answer these once and every page is filled in for you. You can view and "
                "change any of it afterwards.")
    interview.run([])
    st.stop()

if st.session_state.get("adviser"):
    st.markdown("A conversation with Claude, an AI model, in place of a first meeting with an "
                "adviser. It suggests a plan, the app works out every figure, and nothing is "
                "saved until you accept.")
    chat.run(setting_up=True)
    back, form, _ = st.columns([1, 1.6, 3])
    if back.button("Back", icon=":material/arrow_back:"):
        del st.session_state["adviser"]
        st.rerun()
    if form.button("Answer questions instead"):
        del st.session_state["adviser"]
        interview.start()
        st.rerun()
    st.stop()

st.markdown(
    "A financial adviser starts by getting to know you: your situation, your money and "
    "what you want from life. So does this app, except it shows its working and earns "
    "no commission."
)
a, b, c = st.columns(3)
with a.container(border=True):
    st.markdown("**1. Talk it through**")
    st.markdown("Chat with the adviser about your situation, your money and what you want "
                "from life. It suggests goals that fit, and sets up your plan once you accept."
                if explain.enabled() else
                "About ten minutes of questions on your situation, your money and your "
                "plans. You don't need a list of goals; the app works them out with you.")
with b.container(border=True):
    st.markdown("**2. See your plan**")
    st.markdown("For each goal: what it costs, how much to put aside each month, where "
                "to keep the money, and which schemes help. Plus where you could spend less.")
with c.container(border=True):
    st.markdown("**3. Keep it up to date**")
    st.markdown("See and change everything on the app's pages, or tell the adviser what "
                "has changed. Check in once a month to track your net worth and your goals.")

st.markdown("**Have these to hand if you can:** your payslip, your bank app's spending "
            "summary, and the CPF app. Rough figures are fine.")

if explain.enabled():
    left, middle, right = st.columns([1.3, 1.3, 1.6])
    if left.button("Talk to the adviser", type="primary", icon=":material/arrow_forward:"):
        st.session_state["adviser"] = True
        st.rerun()
    if middle.button("Answer questions instead"):
        interview.start()
        st.rerun()
else:
    left, right, _ = st.columns([1, 1.4, 2])
    if left.button("Get started", type="primary", icon=":material/arrow_forward:"):
        interview.start()
        st.rerun()
if right.button("Explore with a sample client"):
    st.session_state["state"] = store.sample(today())
    persist()
    st.rerun()

st.caption(storage_note())
st.caption(DISCLAIMER)
