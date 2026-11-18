import streamlit as st

from fa import goals as goal_engine
from fa import store
from fa.plan import actions
from views.common import (DISCLAIMER, assessments, bullet_chart, md, persist, plan, sgd,
                          show, state, status_badge, today)

pl = plan()
p = pl.profile
items = assessments()

st.title("Replacing My FA")

if not items:
    st.markdown(
        "A financial adviser starts by asking what you want your money to do. So does "
        "this app, except it shows its working and earns no commission."
    )
    a, b, c = st.columns(3)
    with a.container(border=True):
        st.markdown("**1. Answer a few questions**")
        st.markdown("You don't need a list of goals. The app asks about your life, from "
                    "your safety net to retirement, and works your goals out with you.")
    with b.container(border=True):
        st.markdown("**2. Learn what it takes**")
        st.markdown("For each goal you see what you need to know, how much to put aside "
                    "each month, where to keep it, and which schemes help.")
    with c.container(border=True):
        st.markdown("**3. Track your progress**")
        st.markdown("Check in once a month with your balances. The app shows your net "
                    "worth over time and whether each goal is on track.")

    left, right, _ = st.columns([1, 1, 2])
    left.page_link("views/goals.py", label="Start the questions", icon=":material/flag:")
    if right.button("Explore with a sample client"):
        st.session_state["state"] = store.sample(today())
        persist()
        st.rerun()
    st.caption(DISCLAIMER)
    st.stop()

money = goal_engine.budget(items, pl.take_home, p.monthly_expenses)
on_track = sum(a.status != "Behind" for a in items)

a, b, c, d = st.columns(4)
a.metric("Net worth, including CPF", sgd(pl.net_worth))
b.metric("Left over each month", sgd(money["surplus"]),
         help="Take-home pay after CPF, less your monthly spending. Bonus excluded.")
c.metric("Going to your goals", sgd(money["committed"]),
         help="The monthly amounts you have set against your goals.")
d.metric("Goals on track", f"{on_track} of {len(items)}")

st.subheader("Your goals")
show(bullet_chart([a.goal.name for a in items], [a.target for a in items],
                  [a.saved for a in items], have_name="Saved"))
for a in items:
    name, status, detail = st.columns([2, 1, 4])
    name.markdown(f"**{a.goal.name}**")
    status_badge(a.status, status)
    if a.status == "Achieved":
        detail.markdown("Done. Keep it topped up.")
    elif a.goal.kind == "protect":
        detail.markdown(md(f"{sgd(a.target - a.saved)} of cover still to arrange."))
    elif a.status == "On track":
        detail.markdown(md(f"{sgd(a.saved)} of {sgd(a.target)}, due {a.goal.year}."))
    else:
        detail.markdown(md(f"Needs {sgd(a.required_monthly)} a month; {sgd(a.monthly)} "
                           f"goes in now. {sgd(a.shortfall)} a month short."))

st.subheader("What to do next")
todo = []
if not money["affordable"]:
    todo.append((
        "Your goals need more than you have spare",
        f"Together they need {sgd(money['needed'])} a month and you have "
        f"{sgd(money['surplus'])} left after spending. Push a date back, lower a target, "
        "or trim spending.", "Your plan"))
for a in items:
    if a.status == "Behind" and a.goal.kind != "protect":
        todo.append((
            f"Add {sgd(a.shortfall)} a month to {a.goal.name}",
            f"It needs {sgd(a.required_monthly)} a month to be ready by {a.goal.year}. "
            + a.pace, "Your plan"))
todo += [(x.title, x.detail, x.page) for x in actions(pl) if x.page != "Investing"]

for i, (title, detail, page) in enumerate(todo, start=1):
    with st.container(border=True):
        st.markdown(f"**{i}. {md(title)}**")
        st.markdown(md(detail))
        st.caption(f"More on the {page} page")

st.caption(DISCLAIMER)
