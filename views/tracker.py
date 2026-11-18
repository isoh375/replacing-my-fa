import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fa import store
from views.common import (INK_2, SERIES, SURFACE, assessments, base_figure, goals, md,
                          persist, sgd, show, state, status_badge, today)

s = state()
prof = s["profile"]
items = assessments()
MANUAL = {"home", "wedding", "education", "debt", "purchase", "wealth"}

st.title("Tracker")
st.markdown("Check in once a month with your balances. Each check-in is saved, so you "
            "can see where your money is going and whether your goals are keeping pace.")

history = pd.DataFrame(s["snapshots"])
if not history.empty:
    history["net"] = history["cash"] + history["investments"] + history["cpf"] - history["debts"]
    latest = history.iloc[-1]
    a, b, c = st.columns(3)
    change = latest["net"] - history.iloc[-2]["net"] if len(history) > 1 else None
    a.metric("Net worth at last check-in", sgd(latest["net"]),
             delta=None if change is None else f"{change:+,.0f} since the one before")
    b.metric("Check-ins recorded", len(history))
    if len(history) > 1:
        months = len(history) - 1
        c.metric("Average change a month", sgd((latest["net"] - history.iloc[0]["net"]) / months))

with st.expander("Monthly check-in", expanded=history.empty):
    with st.form("checkin"):
        when = st.date_input("Balances as at", today(), max_value=today())
        a, b, c = st.columns(3)
        cash = a.number_input("Cash savings ($)", 0, 10_000_000, int(prof["cash_savings"]), 500)
        inv = b.number_input("Investments ($)", 0, 10_000_000, int(prof["investments"]), 500)
        debts = c.number_input("Outstanding loans ($)", 0, 10_000_000, int(prof["debts"]), 500)
        a, b, c = st.columns(3)
        oa = a.number_input("CPF Ordinary ($)", 0, 5_000_000, int(prof["cpf_oa"]), 500)
        sa = b.number_input("CPF Special ($)", 0, 5_000_000, int(prof["cpf_sa"]), 500)
        ma = c.number_input("CPF MediSave ($)", 0, 500_000, int(prof["cpf_ma"]), 500)

        current = goals()
        manual = [g for g in current if g.kind in MANUAL]
        if manual:
            st.markdown("**Set aside for each goal**")
            for col, g in zip(st.columns(len(manual)), manual):
                label = "repaid" if g.kind == "debt" else "saved"
                g.saved = col.number_input(f"{g.name}, {label} ($)", 0, 10_000_000,
                                           int(g.saved), 500, key=f"checkin_{g.id}")
            st.caption("Your emergency fund and retirement goals are read from the cash "
                       "and investment balances above.")

        if st.form_submit_button("Save check-in", type="primary"):
            prof.update(cash_savings=cash, investments=inv, debts=debts,
                        cpf_oa=oa, cpf_sa=sa, cpf_ma=ma)
            store.set_goals(s, current)
            store.record_snapshot(s, when)
            persist()
            st.rerun()

if history.empty:
    st.info("Save your first check-in to start your history.")
    st.stop()

st.subheader("What you own")
if len(history) < 2:
    st.caption("The chart appears after your second check-in.")
else:
    x = pd.to_datetime(history["month"])
    fig = base_figure(height=380)
    for column, name, colour in zip(["cash", "investments", "cpf"],
                                    ["Cash", "Investments", "CPF"], SERIES):
        fig.add_trace(go.Scatter(x=x, y=history[column], name=name, stackgroup="assets",
                                 mode="lines", line=dict(width=2, color=SURFACE),
                                 fillcolor=colour, hovertemplate="$%{y:,.0f}"))
    fig.update_xaxes(dtick="M1", tickformat="%b %Y")
    show(fig)
    if history["debts"].max() > 0:
        st.caption(md(f"Loans outstanding at the last check-in: {sgd(latest['debts'])}. "
                      "Net worth is what you own less this."))

with st.expander("Show the check-ins as a table"):
    table = history[["month", "cash", "investments", "cpf", "debts", "net"]].rename(columns={
        "month": "Month", "cash": "Cash", "investments": "Investments", "cpf": "CPF",
        "debts": "Loans", "net": "Net worth"})
    st.dataframe(table, hide_index=True, width="stretch")

if items:
    st.subheader("Goal progress")
    for a in items:
        name, bar, status = st.columns([2, 4, 1])
        name.markdown(f"**{a.goal.name}**")
        bar.progress(a.progress, text=md(f"{sgd(a.saved)} of {sgd(a.target)}"))
        status_badge(a.status, status)

    tracked = [a for a in items if a.goal.kind != "protect"]
    if tracked and len(history) > 1:
        chosen = st.selectbox("History of one goal", tracked, format_func=lambda a: a.goal.name)
        series = [snap.get("goals", {}).get(chosen.goal.id) for snap in s["snapshots"]]
        fig = base_figure(height=300)
        fig.add_trace(go.Scatter(x=pd.to_datetime(history["month"]), y=series, mode="lines+markers",
                                 line=dict(width=2, color=SERIES[0]), marker=dict(size=8),
                                 name="Saved", hovertemplate="$%{y:,.0f}"))
        fig.add_hline(y=chosen.target, line=dict(color=INK_2, width=1, dash="dash"),
                      annotation_text=f"Target {sgd(chosen.target)}",
                      annotation_position="top left", annotation_font_color=INK_2)
        fig.update_xaxes(dtick="M1", tickformat="%b %Y")
        fig.update_yaxes(rangemode="tozero")
        fig.update_layout(showlegend=False)
        show(fig)
