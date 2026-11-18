import streamlit as st

from fa import goals as goal_engine
from views.common import assessments, md, plan, sgd, status_badge

pl = plan()
p = pl.profile
items = assessments()

st.title("Your plan")

if not items:
    st.info("Set a goal first and this page will explain what it takes.")
    st.page_link("views/goals.py", label="Set my goals", icon=":material/flag:")
    st.stop()

money = goal_engine.budget(items, pl.take_home, p.monthly_expenses)

st.subheader("Can you afford all of it?")
a, b, c = st.columns(3)
a.metric("Left over each month", sgd(money["surplus"]),
         help="Take-home pay after CPF, less your monthly spending.")
b.metric("Your goals need", sgd(money["needed"]),
         help="From your pocket each month, after CPF contributions that count towards a home.")
c.metric("You have committed", sgd(money["committed"]))
if money["affordable"]:
    st.markdown(md(
        f"Yes. Your goals need {sgd(money['needed'])} a month and you have "
        f"{sgd(money['surplus'])} left after spending, so "
        f"{sgd(money['surplus'] - money['needed'])} stays free."))
else:
    st.markdown(md(
        f"Not as they stand. Your goals need {sgd(money['needed'])} a month and you have "
        f"{sgd(money['surplus'])} left after spending. Fund them in the order below and "
        "push back the date or lower the target of the ones at the bottom."))
st.caption("Order of priority: emergency fund and protection first, then debts, then "
           "goals by how soon they fall due.")

order = {"emergency": 0, "protect": 1, "debt": 2}
matched = {s.name: (s, m) for s, m in pl.matches}

for a in sorted(items, key=lambda a: (order.get(a.goal.kind, 3), a.goal.year)):
    g = a.goal
    with st.container(border=True):
        head, badge = st.columns([5, 1])
        head.subheader(g.name, anchor=False)
        status_badge(a.status, badge)
        if why := g.details.get("why"):
            st.caption(md(why))

        w, x, y, z = st.columns(4)
        if g.kind == "protect":
            w.metric("Cover needed", sgd(a.target))
            x.metric("Cover in place", sgd(a.saved))
            y.metric("Still to arrange", sgd(a.target - a.saved))
        else:
            w.metric("Target", sgd(a.target), help="In today's dollars.")
            x.metric("Saved so far", sgd(a.saved), delta=f"{a.progress:.0%} of target",
                     delta_color="off")
            y.metric("Needed each month", sgd(a.required_monthly),
                     help=f"To be ready by {g.year}, at {a.real_rate:.1%} a year after "
                          "inflation.")
            z.metric("Going in now", sgd(a.monthly),
                     delta=None if a.status == "Achieved" else (
                         f"-{sgd(a.shortfall)} short" if a.shortfall > 0 else "Enough"),
                     help="Includes CPF contributions where they count towards the goal.")
        if g.kind != "protect":
            st.progress(a.progress)

        left, right = st.columns(2)
        left.markdown("**What you need to know**")
        left.markdown(md("\n".join(f"- {line}" for line in a.lessons)))
        right.markdown("**How to get there**")
        steps = list(a.steps)
        if a.status == "Behind" and g.kind != "protect":
            steps.insert(0, f"Add {sgd(a.shortfall)} a month. {a.pace}")
        right.markdown(md("\n".join(f"- {line}" for line in steps)))

        helpful = [matched[name] for name in a.schemes if name in matched]
        if helpful:
            right.markdown("**Schemes that help you**")
            for scheme, match in helpful:
                value = f" ({match.value_label}: {sgd(match.value)})" if match.value else ""
                right.markdown(md(f"- [{scheme.name}]({scheme.url}){value}"))
        if a.page:
            st.caption(f"The full working is on the {a.page} page.")
