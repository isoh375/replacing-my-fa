import plotly.graph_objects as go
import streamlit as st

from fa import invest
from fa import constants as c
from fa import spending as sp
from views.common import (INK_2, SERIES, SURFACE, assessments, base_figure, md, persist, plan,
                          sgd, show, state)

s = state()
prof = s["profile"]
pl = plan()
p = pl.profile
spending = sp.clean(p.spending)

st.title("Spending")
st.markdown("Where your money goes each month, split into needs and wants, and what "
            "spending less on the wants would do for your goals.")


def category_inputs(container, current: dict, prefix: str) -> dict:
    values = {}
    for kind, heading in (("need", "Needs"), ("want", "Wants")):
        container.markdown(f"*{heading}*")
        keys = [k for k, cat in sp.CATEGORIES.items() if cat.kind == kind]
        for row in range(0, len(keys), 4):
            for col, k in zip(container.columns(4), keys[row:row + 4]):
                values[k] = col.number_input(
                    f"{sp.CATEGORIES[k].label} ($)", 0, 1_000_000,
                    int(current[k]) if k in current else None, 50, placeholder="0",
                    help=sp.CATEGORIES[k].help, key=f"{prefix}_{k}")
    return sp.clean(values)


label = "Change your spending" if spending else "Enter your spending by category"
with st.expander(label, expanded=not spending), st.form("spending_form", border=False):
    entered = category_inputs(st, spending, "edit")
    if st.form_submit_button("Save spending", type="primary"):
        prof["spending"] = entered
        if entered:
            prof["monthly_expenses"] = sum(entered.values())
        persist()
        st.rerun()

if not spending:
    if p.monthly_expenses:
        st.info(md(f"So far you have only given a total of {sgd(p.monthly_expenses)} a "
                   "month. Split it into categories above to see where it goes and where "
                   "you could spend less."), icon=":material/receipt_long:")
    st.stop()

b = sp.breakdown(spending, pl.take_home)

# ---- The 50/30/20 check ---------------------------------------------------
st.subheader("Where your take-home pay goes")
w, x, y, z = st.columns(4)
w.metric("Take-home pay", sgd(b.take_home), help="Monthly salary after your CPF contribution. "
         "Bonus excluded.")
x.metric("Needs", sgd(b.needs), delta=f"{b.share(b.needs):.0%} of take-home", delta_color="off", delta_arrow="off")
y.metric("Wants", sgd(b.wants), delta=f"{b.share(b.wants):.0%} of take-home", delta_color="off", delta_arrow="off")
z.metric("Left to save", sgd(b.left), delta=f"{b.share(b.left):.0%} of take-home",
         delta_color="off", delta_arrow="off")

PARTS = ("Needs", "Wants", "Left to save")
COLOURS = [SERIES[0], SERIES[1], SERIES[2]]
guide = [sp.GUIDE["needs"], sp.GUIDE["wants"], sp.GUIDE["saving"]]
yours = [b.needs, b.wants, max(0.0, b.left)]


def donut(values, title, hover):
    fig = base_figure(height=320)
    fig.add_trace(go.Pie(
        labels=PARTS, values=values, hole=0.55, sort=False, direction="clockwise",
        marker=dict(colors=COLOURS, line=dict(color=SURFACE, width=2)),
        texttemplate="%{percent:.0%}", insidetextorientation="horizontal",
        textfont=dict(color="#ffffff", size=14), hovertemplate=hover))
    fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), showlegend=True,
                      legend=dict(orientation="h", y=-0.05, x=0.5, xanchor="center",
                                  traceorder="normal"),
                      annotations=[dict(text=title, showarrow=False, font=dict(size=15,
                                                                               color=INK_2))])
    return fig


left_col, right_col = st.columns(2)
with left_col:
    st.markdown("**Your take-home pay**")
    show(donut(yours, sgd(b.take_home),
               "%{label}: $%{value:,.0f}<br>%{percent} of "
               + ("take-home" if b.left >= 0 else "spending") + "<extra></extra>"))
with right_col:
    st.markdown("**The 50/30/20 guide**")
    show(donut(guide, "50/30/20", "%{label}: %{percent}<extra></extra>"))
if b.left < 0:
    st.warning(md(f"You spend {sgd(-b.left)} a month more than you take home, so nothing "
                  "is left to save. The chart on the left shows your spending only."),
               icon=":material/warning:")

checks = b.checks
rows = [("Needs", "needs", f"at most {sp.GUIDE['needs']:.0%}"),
        ("Wants", "wants", f"at most {sp.GUIDE['wants']:.0%}"),
        ("Saving", "saving", f"at least {sp.GUIDE['saving']:.0%}")]
for name, key, guide in rows:
    share, ok = checks[key]
    a, bdg, txt = st.columns([1, 1, 4])
    a.markdown(f"**{name}**")
    bdg.badge("Within the guide" if ok else "Outside the guide",
              icon=":material/check_circle:" if ok else ":material/warning:",
              color="green" if ok else "orange")
    txt.markdown(f"{share:.0%} of take-home pay; the guide is {guide}.")
st.caption("The 50/30/20 rule, from the book All Your Worth by Elizabeth Warren and Amelia "
           "Warren Tyagi. It is a rule of thumb: in Singapore, high rent or supporting "
           "parents can push needs above 50% for good reasons.")
if b.left < 0:
    st.warning(md(f"You spend {sgd(-b.left)} a month more than your take-home pay. "
                  "That gap is coming from savings, a bonus or debt, and closing it comes "
                  "before any other goal."), icon=":material/warning:")

# ---- By category ----------------------------------------------------------
st.subheader("By category")
ordered = sorted(spending.items(), key=lambda kv: kv[1])
fig = base_figure(height=60 + 34 * len(ordered))
for kind, name, colour in (("need", "Needs", SERIES[0]), ("want", "Wants", SERIES[1])):
    items = [(k, v) for k, v in ordered if sp.CATEGORIES[k].kind == kind]
    fig.add_trace(go.Bar(
        y=[sp.CATEGORIES[k].label for k, _ in items], x=[v for _, v in items],
        orientation="h", name=name, marker_color=colour,
        customdata=[f"{v / b.take_home:.0%}" if b.take_home else "" for _, v in items],
        hovertemplate="$%{x:,.0f} a month, %{customdata} of take-home<extra></extra>"))
fig.update_layout(hovermode="closest", bargap=0.3)
fig.update_yaxes(categoryorder="array", categoryarray=[sp.CATEGORIES[k].label for k, _ in ordered],
                 tickprefix="", tickformat=None, showgrid=False)
fig.update_xaxes(tickprefix="$", tickformat="~s", showgrid=True)
show(fig)

# ---- Where to spend less --------------------------------------------------
wants = sorted(((k, v) for k, v in spending.items() if sp.CATEGORIES[k].kind == "want"),
               key=lambda kv: -kv[1])
st.subheader("Where you could spend less")
if not wants:
    st.markdown("You haven't listed any wants. Look at the needs below instead.")
else:
    st.markdown("Wants are the quickest place to cut back. Slide each one to try a "
                "smaller amount and see what the difference would do.")
    cuts = {}
    for k, amount in wants:
        cat = sp.CATEGORIES[k]
        with st.container(border=True):
            left, right = st.columns([3, 2])
            left.markdown(md(f"**{cat.label}**: {sgd(amount)} a month"))
            left.caption(md(cat.tip))
            cuts[k] = right.slider(f"Spend less on {cat.label.lower()} by", 0, int(amount), 0,
                                   step=10, format="$%d", key=f"cut_{k}")
    freed = sum(cuts.values())

    if freed <= 0:
        st.caption("Move a slider to see what cutting back would do.")
    else:
        rate = invest.real_return(pl.portfolio.expected_return, c.LOW_COST_FEE)
        grown = sp.future_value(freed, pl.years_to_retire, rate)
        sims = invest.simulate(p.investments, p.monthly_investment + freed,
                               pl.years_to_retire, pl.portfolio)
        chance = float((sims[:, -1] >= pl.target).mean())

        st.markdown("**What that would do**")
        w, x, y, z = st.columns(4)
        w.metric("Freed up each month", sgd(freed))
        x.metric("Each year", sgd(freed * 12))
        y.metric(f"Invested until {p.retire_age}", sgd(grown),
                 help="In today's dollars, invested in your model portfolio after fees.")
        z.metric(f"Chance of retiring at {p.retire_age}", f"{chance:.0%}",
                 delta=f"{chance - pl.success_probability:+.0%} on today",
                 help="If the money freed up is invested each month for retirement.")

        plan_for = sp.allocate(freed, assessments())
        if plan_for:
            st.markdown("Or put it towards the goals that are behind, most urgent first:")
            for name, shortfall, covered in plan_for:
                if covered >= shortfall:
                    st.markdown(md(f"- **{name}**: covers the whole {sgd(shortfall)} a "
                                   "month it is short, putting it back on track."))
                elif covered > 0:
                    st.markdown(md(f"- **{name}**: covers {sgd(covered)} of the "
                                   f"{sgd(shortfall)} a month it is short."))
                else:
                    st.markdown(md(f"- **{name}**: nothing left for this one; it is still "
                                   f"{sgd(shortfall)} a month short."))

        if st.button("Make these my new spending figures", type="primary"):
            prof["spending"] = sp.clean({k: v - cuts.get(k, 0) for k, v in spending.items()})
            prof["monthly_expenses"] = sum(prof["spending"].values())
            for k in cuts:
                st.session_state.pop(f"cut_{k}", None)
            persist()
            st.rerun()
        st.caption("Saving the new figures lowers your monthly spending everywhere in the "
                   "app. Remember to set the money aside on payday, or it tends to get spent.")

# ---- Needs worth a second look -------------------------------------------
flagged = sp.flags(spending, p)
if flagged:
    st.subheader("Needs worth a second look")
    for k, why in flagged:
        with st.container(border=True):
            st.markdown(f"**{sp.CATEGORIES[k].label}**")
            st.markdown(md(why))
            st.caption(md(sp.CATEGORIES[k].tip))
