import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fa import constants as c
from fa import needs
from views.common import INK, SERIES, TRACK, base_figure, md, plan, sgd, show

pl = plan()
p = pl.profile

st.title("Protection")
st.markdown(
    "The question an adviser should answer is how much cover you need, not which product "
    "to buy. Each bar shows what you have against what the guideline says you need."
)

rows = [pl.emergency] + pl.gaps
labels = [g.name for g in rows][::-1]
need = [g.need for g in rows][::-1]
have = [min(g.have, g.need) if g.need else g.have for g in rows][::-1]

fig = base_figure(height=300)
fig.add_trace(go.Bar(y=labels, x=need, orientation="h", name="Needed", marker_color=TRACK,
                     hovertemplate="Needed: $%{x:,.0f}<extra></extra>"))
fig.add_trace(go.Bar(y=labels, x=have, orientation="h", name="You have",
                     marker_color=SERIES[0], width=0.35,
                     hovertemplate="You have: $%{x:,.0f}<extra></extra>"))
fig.update_layout(barmode="overlay", hovermode="closest", bargap=0.35)
fig.update_xaxes(tickprefix="$", tickformat="~s", showgrid=True, gridcolor=TRACK)
fig.update_yaxes(tickprefix="", tickformat=None, showgrid=False, tickfont_color=INK)
show(fig)

st.dataframe(
    pd.DataFrame({
        "Need": [g.name for g in rows],
        "Guideline": [sgd(g.need) for g in rows],
        "You have": [sgd(g.have) for g in rows],
        "Gap": [sgd(g.gap) for g in rows],
        "How it is worked out": [g.basis for g in rows],
    }),
    hide_index=True, width="stretch",
)

rule, actual, _ = pl.gaps
st.subheader("Why there are two death cover figures")
st.markdown(md(
    f"The rule of thumb gives {sgd(rule.need)}. Working from your own debts, dependants "
    f"and savings gives {sgd(actual.need)}. The rule of thumb assumes someone relies on "
    "your income for about nine years; if nobody does, it overstates what you need, and "
    "cover you don't need is money not invested."
))

st.subheader("Hospital bills")
if p.has_shield_plan:
    st.markdown("You have an Integrated Shield Plan on top of MediShield Life. Check that "
                "the ward class it covers is the one you would actually choose.")
else:
    st.markdown("You are covered by MediShield Life only. It is sized for B2 and C wards "
                "in public hospitals; a private hospital stay would be mostly out of pocket.")

st.subheader("What it should cost")
st.markdown(md(
    f"MoneySense suggests spending no more than {c.INSURANCE_BUDGET_SHARE:.0%} of income "
    f"on protection, which is {sgd(needs.premium_budget(p))} a year for you. Term "
    "insurance usually covers these gaps for a fraction of that; a quote far above it is "
    "likely bundling an investment you could buy more cheaply yourself."
))
st.caption(f"Benchmarks: MAS and MoneySense Basic Financial Planning Guide. Checked {c.AS_OF}.")
