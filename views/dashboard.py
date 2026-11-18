import streamlit as st

from fa import goals as goal_engine
from fa.plan import todo
from views.common import DISCLAIMER, assessments, bullet_chart, md, plan, sgd, show, status_badge

pl = plan()
p = pl.profile
items = assessments()

st.title("Replacing My FA")

if flash := st.session_state.pop("flash", None):
    st.success(flash, icon=":material/check_circle:")
    a, b, c, _ = st.columns([1, 1, 1, 2])
    a.page_link("views/profile.py", label="Your profile", icon=":material/person:")
    b.page_link("views/spending.py", label="Your spending", icon=":material/receipt_long:")
    c.page_link("views/goals.py", label="Your goals", icon=":material/flag:")

if not items:
    st.markdown("You have no goals yet. Add some on the Goals page, or go through the "
                "questions again there.")
    st.page_link("views/goals.py", label="Go to Goals", icon=":material/flag:")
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
for i, x in enumerate(todo(pl, items), start=1):
    with st.container(border=True):
        st.markdown(f"**{i}. {md(x.title)}**")
        st.markdown(md(x.detail))
        st.caption(f"More on the {x.page} page")

st.caption(DISCLAIMER)
