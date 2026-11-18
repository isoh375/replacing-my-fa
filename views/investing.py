import numpy as np
import plotly.graph_objects as go
import streamlit as st

from fa import constants as c
from fa import invest
from views.common import BAND, INK_2, SERIES, SURFACE, base_figure, md, plan, sgd, show

pl = plan()
p = pl.profile
port = pl.portfolio
years = pl.years_to_retire
ages = np.arange(p.age, p.age + years + 1)

st.title("Investing")

st.subheader(f"Your risk profile: {pl.risk_label}")
st.markdown(
    f"From your answers on the Profile page and {years} years until you need the money, the "
    f"model portfolio holds {pl.equity_share:.0%} in equities."
    + (" Your answers pointed higher, but the time horizon is too short to ride out a "
       "bad stretch, so it is capped." if pl.equity_capped else "")
)

fig = base_figure(height=120)
for (name, weight), color in zip(port.weights.items(), SERIES):
    if weight > 0:
        fig.add_trace(go.Bar(
            x=[weight], y=[""], orientation="h", name=name, marker_color=color,
            marker_line=dict(color=SURFACE, width=2), text=f"{weight:.0%}",
            textposition="inside", insidetextfont_color="#ffffff",
            hovertemplate=f"{name}: {weight:.0%}<extra></extra>"))
fig.update_layout(barmode="stack", hovermode="closest")
fig.update_xaxes(visible=False, range=[0, 1])
fig.update_yaxes(visible=False)
show(fig)

a, b, d = st.columns(3)
a.metric("Expected return, before inflation", f"{port.expected_return:.1%}")
b.metric("Expected return, after inflation and fees",
         f"{invest.real_return(port.expected_return, c.LOW_COST_FEE):.1%}")
d.metric("Typical yearly swing", f"±{port.volatility:.0%}")
st.caption(
    "Each part can be bought as one low-cost fund: a global equity index ETF, a Singapore "
    "government bond ETF, and Singapore Savings Bonds or a cash fund."
)

st.subheader(f"Will you reach {sgd(pl.target)} by {p.retire_age}?")
low, mid, high = np.percentile(pl.simulations, [10, 50, 90], axis=0)
fig = base_figure(height=400, x_title="Age")
fig.add_trace(go.Scatter(x=ages, y=high, mode="lines", line=dict(width=0),
                         showlegend=False, hoverinfo="skip"))
fig.add_trace(go.Scatter(x=ages, y=low, mode="lines", line=dict(width=0), fill="tonexty",
                         fillcolor=BAND, name="8 in 10 outcomes", hoverinfo="skip"))
fig.add_trace(go.Scatter(x=ages, y=high, mode="lines", line=dict(width=0), showlegend=False,
                         name="Good markets", hovertemplate="$%{y:,.0f}"))
fig.add_trace(go.Scatter(x=ages, y=mid, mode="lines", line=dict(width=2, color=SERIES[0]),
                         name="Median outcome", hovertemplate="$%{y:,.0f}"))
fig.add_trace(go.Scatter(x=ages, y=low, mode="lines", line=dict(width=0), showlegend=False,
                         name="Poor markets", hovertemplate="$%{y:,.0f}"))
fig.add_hline(y=pl.target, line=dict(color=INK_2, width=1, dash="dash"),
              annotation_text=f"Target {sgd(pl.target)}", annotation_position="top left",
              annotation_font_color=INK_2)
show(fig)

a, b, d = st.columns(3)
a.metric("Chance of reaching the target", f"{pl.success_probability:.0%}")
b.metric("Median outcome", sgd(mid[-1]))
surplus = p.monthly_investment - pl.required_monthly
d.metric("Monthly investment for a 3-in-4 chance", sgd(pl.required_monthly),
         delta=(f"You invest {sgd(surplus)} more than this" if surplus >= 0
                else f"-{sgd(-surplus)} short each month"))
st.caption(
    f"Today's dollars. 2,000 simulated market paths with {sgd(p.investments)} invested "
    f"now and {sgd(p.monthly_investment)} added each month, rising with inflation. The "
    f"target funds {sgd(p.retirement_income)} a month to age {c.PLANNING_AGE} after CPF LIFE."
)

st.subheader("What fees cost you")
cheap, costly = invest.fee_drag(p.investments, p.monthly_investment, years, port.expected_return)
fig = base_figure(height=320, x_title="Age")
fig.add_trace(go.Scatter(x=ages, y=cheap, mode="lines", line=dict(width=2, color=SERIES[0]),
                         name=f"Low-cost funds ({c.LOW_COST_FEE:.1%} a year)",
                         hovertemplate="$%{y:,.0f}"))
fig.add_trace(go.Scatter(x=ages, y=costly, mode="lines", line=dict(width=2, color=SERIES[1]),
                         name=f"Typical advised product ({c.TYPICAL_ADVISED_FEE:.1%} a year)",
                         hovertemplate="$%{y:,.0f}"))
show(fig)
st.markdown(md(
    f"Same portfolio, same contributions. Paying {c.TYPICAL_ADVISED_FEE:.1%} a year "
    f"instead of {c.LOW_COST_FEE:.1%} leaves you with {sgd(cheap[-1] - costly[-1])} less "
    f"at {p.retire_age}, which is {(cheap[-1] - costly[-1]) / cheap[-1]:.0%} of the pot. "
    "This is the main cost of a commission-paid adviser, and it rarely appears on a statement."
))

with st.expander("Assumptions"):
    st.markdown("\n".join(
        f"- {name}: {ret:.1%} a year expected return, {vol:.1%} volatility"
        for name, (ret, vol) in c.ASSET_CLASSES.items())
        + f"\n- Inflation {c.INFLATION:.0%}; equity and bond correlation "
          f"{c.EQUITY_BOND_CORRELATION}; returns are lognormal and independent month to month."
          "\n- These are planning assumptions, not forecasts. Real markets have fatter tails.")
