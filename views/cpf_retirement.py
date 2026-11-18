import plotly.graph_objects as go
import streamlit as st

from fa import constants as c
from views.common import SERIES, SURFACE, base_figure, md, plan, sgd, show

pl = plan()
p = pl.profile
con = pl.contribution
df = pl.cpf_projection

st.title("CPF and retirement")

st.subheader("This year's contributions")
a, b, d, e = st.columns(4)
a.metric("You pay in", sgd(con.employee))
b.metric("Your employer pays in", sgd(con.employer))
d.metric("To Ordinary Account", sgd(con.oa))
e.metric("To Special and MediSave", sgd(con.sa_ra + con.ma))
if p.monthly_income > c.OW_CEILING_MONTHLY:
    st.caption(md(f"CPF is only paid on the first {sgd(c.OW_CEILING_MONTHLY)} of monthly salary."))

st.subheader("Where your balances are heading")
fig = base_figure(height=400, x_title="Age")
for name, color in zip(["OA", "SA", "MA", "RA"], SERIES):
    fig.add_trace(go.Scatter(
        x=df["Age"], y=df[name], name={"OA": "Ordinary", "SA": "Special", "MA": "MediSave",
                                       "RA": "Retirement"}[name],
        stackgroup="cpf", mode="lines", line=dict(width=2, color=SURFACE), fillcolor=color,
        hovertemplate="$%{y:,.0f}"))
show(fig)
st.caption(
    "Dollars of the day, not adjusted for inflation. At 55 the Special Account closes and "
    "savings up to the Full Retirement Sum move into the Retirement Account."
)
with st.expander("Show the figures as a table"):
    st.dataframe(df.round(0), hide_index=True, width="stretch")

st.subheader("What CPF LIFE should pay you")
a, b, d = st.columns(3)
a.metric("Retirement Account at 65", sgd(pl.ra_at_65))
b.metric("Monthly payout from 65", sgd(pl.cpf_life_monthly))
d.metric("In today's dollars", sgd(pl.cpf_life_today),
         help=f"Deflated at {c.INFLATION:.0%} a year from now until you turn 65.")

shortfall = max(0.0, p.retirement_income - pl.cpf_life_today)
st.markdown(md(
    f"You want {sgd(p.retirement_income)} a month in today's dollars. CPF LIFE covers "
    f"about {sgd(pl.cpf_life_today)} of that, leaving {sgd(shortfall)} a month to come "
    f"from your own investments"
    + (f", plus all of it for the {c.CPF_LIFE_START_AGE - p.retire_age} years before "
       f"payouts start at {c.CPF_LIFE_START_AGE}." if p.retire_age < c.CPF_LIFE_START_AGE else ".")
    + f" That works out to a target of {sgd(pl.target)} at {p.retire_age}; the Investing "
    "page shows whether you are on track."
))

with st.expander("Assumptions and limits"):
    st.markdown(md(
        f"- Contribution rates, the {sgd(c.OW_CEILING_MONTHLY)} wage ceiling and interest "
        f"rates ({c.OA_RATE:.1%} OA, {c.SMRA_RATE:.0%} SA, MA and RA, plus extra interest) "
        "stay at 2026 levels.\n"
        f"- Salary grows 3% a year; retirement and healthcare sums grow {c.SUMS_GROWTH:.1%} a year.\n"
        "- The payout uses the ratio in CPF Board's 2026 Standard Plan illustration "
        f"({sgd(c.FRS_2026)} at 55 paying about $1,780 a month from 65). Your real payout "
        "is set when you turn 65.\n"
        "- Ordinary Account savings left at 65 are not counted towards retirement income, "
        "which makes the shortfall conservative.\n"
        "- Yearly steps, so figures differ slightly from CPF's monthly calculators."
    ))
st.caption(f"Sources: CPF Board contribution, allocation and interest rate tables. Checked {c.AS_OF}.")
