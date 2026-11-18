import streamlit as st

from fa import goals as goal_engine
from fa.goals import KINDS, ONE_ONLY
from views import interview
from views.common import goals, md, plan, save_goals, sgd, today

p = plan().profile
current = goals()

st.title("Goals")

if not st.session_state["state"]["profile_confirmed"]:
    st.info("The figures below start from a sample profile. Fill in your own on the "
            "Profile page so that costs and grants are worked out for you.",
            icon=":material/person:")

if not current and "interview" not in st.session_state:
    interview.start()

if "interview" in st.session_state:
    if not current:
        st.markdown("You don't need to know your goals yet. Answer a few questions about "
                    "your life and the app will work them out with you.")
    interview.run(p, current)
    st.stop()

if flash := st.session_state.pop("flash", None):
    st.success(flash, icon=":material/check_circle:")

if st.button("Go through the questions again", icon=":material/quiz:"):
    interview.start()
    st.rerun()

with st.expander("Or add a single goal from a list"):
    options = [k for k in KINDS if not (k in ONE_ONLY and k in {g.kind for g in current})]
    kind = st.selectbox("Goal", options, format_func=lambda k: KINDS[k][0])
    if st.button("Add goal"):
        save_goals(current + [goal_engine.default_goal(kind, p, today())])
        st.rerun()

if not current:
    st.stop()

st.subheader("Your goals")
st.caption("Amounts are in today's dollars. Open a goal to change it.")
year_now = today().year

for i, g in enumerate(current):
    summary = {"retirement": f"at {g.details.get('retire_age')}",
               "protect": "cover in place"}.get(g.kind, f"{sgd(g.target)} by {g.year}")
    with st.expander(f"{g.name}: {summary}"):
        if why := g.details.get("why"):
            st.caption(md(why))
        with st.form(f"goal_{g.id}", border=False):
            g.name = st.text_input("Name", g.name)
            if g.kind == "retirement":
                a, b, c = st.columns(3)
                g.details["retire_age"] = a.number_input(
                    "Retire at", p.age + 1, 75, max(p.age + 1, int(g.details["retire_age"])))
                g.details["income"] = b.number_input(
                    "Monthly income wanted ($)", 0, 30_000, int(g.details["income"]), 100)
                g.monthly = c.number_input("Invested each month ($)", 0, 30_000, int(g.monthly), 50)
                g.year = year_now + g.details["retire_age"] - p.age
                st.caption("Progress is read from the investments on your Profile page.")
            elif g.kind == "protect":
                st.caption("This goal is met when the insurance on your Profile page "
                           "covers the needs worked out on the Protection page.")
            elif g.kind == "home":
                a, b, c = st.columns(3)
                g.details["price"] = a.number_input(
                    "Flat price ($)", 100_000, 3_000_000, int(g.details["price"]), 10_000)
                g.details["renovation"] = b.number_input(
                    "Renovation budget ($)", 0, 300_000, int(g.details["renovation"]), 5_000)
                g.year = c.number_input("Year you need the money", year_now + 1, year_now + 40,
                                        max(g.year, year_now + 1))
                a, b = st.columns(2)
                g.saved = a.number_input("Set aside so far, CPF OA and cash ($)",
                                         0, 3_000_000, int(g.saved), 1_000)
                g.monthly = b.number_input("Extra cash saved each month ($)",
                                           0, 30_000, int(g.monthly), 50)
                grant = goal_engine.housing_grant(p)
                g.target = goal_engine.home_target(g.details["price"], g.details["renovation"], grant)
                st.caption(md(f"Upfront amount: 25% of the price, less a {sgd(grant)} grant, "
                              f"plus renovation = {sgd(g.target)}."))
            else:
                a, b = st.columns(2)
                g.target = a.number_input("Target ($)", 0, 10_000_000, int(g.target), 1_000)
                g.year = b.number_input("Year you need the money", year_now + 1, year_now + 60,
                                        max(g.year, year_now + 1))
                a, b = st.columns(2)
                if g.kind == "emergency":
                    a.caption("Progress is read from the cash savings on your Profile page.")
                else:
                    label = "Repaid so far ($)" if g.kind == "debt" else "Saved so far ($)"
                    g.saved = a.number_input(label, 0, 10_000_000, int(g.saved), 500)
                g.monthly = b.number_input("Put towards it each month ($)",
                                           0, 30_000, int(g.monthly), 50)

            save, remove, _ = st.columns([1, 1, 4])
            if save.form_submit_button("Save", type="primary"):
                save_goals(current)
                st.rerun()
            if remove.form_submit_button("Remove goal"):
                save_goals(current[:i] + current[i + 1:])
                st.rerun()

st.page_link("views/roadmap.py", label="See what each goal takes", icon=":material/map:")
