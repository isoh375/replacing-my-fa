import json

import streamlit as st

from datetime import date

from fa import cpf, store
from fa.discovery import SALARY_BASES, STAGES
from fa.invest import RISK_QUESTIONS
from views.common import (auth_enabled, current_user, get_store, persist, plan, sgd, state,
                          storage_note, today)

s = state()
d = s["profile"]
pl = plan()
p = pl.profile


def section(title: str, items: list) -> None:
    """A bordered card of figures, four to a row. Items are (label, value[, help])."""
    with st.container(border=True):
        st.markdown(f"**{title}**")
        for row in range(0, len(items), 4):
            for col, item in zip(st.columns(4), items[row:row + 4]):
                label, value, help_text = item[0], item[1], item[2] if len(item) > 2 else None
                if value[:1].isdigit() or value[:1] == "$":
                    col.metric(label, value, help=help_text)
                else:   # words are shown smaller than figures so they aren't cut off
                    col.caption(label, help=help_text)
                    col.markdown(f"<div style='font-size:1.3rem;font-weight:600;"
                                 f"line-height:1.3'>{value}</div>", unsafe_allow_html=True)


st.title("Profile")
st.markdown("The fact-find an adviser would take. Every figure in the app is worked out "
            "from these answers.")

if s["profile_confirmed"]:
    if s.get("profile_updated"):
        updated = date.fromisoformat(s["profile_updated"])
        st.caption(f"Last updated {updated:%d %b %Y}.")

    home = ("Own a home" if p.owns_property
            else "First-time buyer" if p.first_timer else "Not a first-timer")
    section("About you", [
        ("Age", str(p.age)),
        ("Stage of life", STAGES[p.life_stage].label if p.life_stage in STAGES else "Not set",
         STAGES[p.life_stage].focus if p.life_stage in STAGES else None),
        ("Citizenship", "Singapore citizen" if p.citizen else "Not a citizen"),
        ("Situation", "With a partner" if p.married else "Single"),
        ("Home", home),
        ("People relying on you", str(p.dependants),
         f"For about {p.years_of_support} more years." if p.dependants else None),
    ])

    left_over = pl.take_home - p.monthly_expenses
    income = [("Monthly salary, before CPF", sgd(p.monthly_income))]
    if p.married:
        income.append(("Partner's salary, before CPF", sgd(p.partner_income)))
    income += [
        ("Yearly bonus", sgd(p.annual_bonus)),
        ("Take-home after CPF", sgd(pl.take_home), "Monthly salary less your CPF contribution."),
        ("Monthly spending", sgd(p.monthly_expenses)),
        ("Left over each month", sgd(left_over)),
    ]
    section("Income and spending", income)
    st.page_link("views/spending.py", label="See where your spending goes",
                 icon=":material/receipt_long:")

    section("What you own and owe", [
        ("Cash savings", sgd(p.cash_savings)),
        ("Investments", sgd(p.investments)),
        ("CPF Ordinary", sgd(p.cpf_oa)),
        ("CPF Retirement" if p.age >= 55 else "CPF Special", sgd(p.cpf_sa)),
        ("CPF MediSave", sgd(p.cpf_ma)),
        ("Loans", sgd(p.debts)),
        ("Net worth", sgd(pl.net_worth), "Everything above, CPF included, less loans."),
    ])

    section("Insurance", [
        ("Death and disability cover", sgd(p.cover_death)),
        ("Critical illness cover", sgd(p.cover_ci)),
        ("Hospital cover", "Integrated Shield" if p.has_shield_plan else "MediShield Life only"),
    ])

    section("Investing and retirement", [
        ("Risk profile", pl.risk_label),
        ("Equities in your portfolio", f"{pl.equity_share:.0%}",
         "Set by your risk answers and how long until you need the money."),
        ("Invested each month", sgd(p.monthly_investment)),
        ("Retire at", str(p.retire_age)),
        ("Monthly income wanted", sgd(p.retirement_income), "In today's dollars."),
    ])

    st.caption("To change your answers, edit the details below, or go through the "
               "questions again on the Goals page.")
else:
    st.info("Your profile fills itself in as you answer the questions on the Goals page.",
            icon=":material/quiz:")
    st.page_link("views/goals.py", label="Answer the questions", icon=":material/quiz:")

edit_label = "Edit your details" if s["profile_confirmed"] else "Or fill it in directly"
expander = st.expander(edit_label)
basis = expander.radio("Enter salaries as", list(SALARY_BASES), format_func=SALARY_BASES.get,
                       index=list(SALARY_BASES).index(d.get("salary_basis", "gross")),
                       horizontal=True, key="profile_salary_basis")
net = basis == "net"
shown = lambda name: int(round(cpf.take_home(int(d["age"]), d[name]) if net else d[name]))
with expander, st.form("profile"):
    st.subheader("About you")
    stages = list(STAGES)
    life_stage = st.radio("Stage of life", stages, format_func=lambda k: STAGES[k].label,
                          index=stages.index(d["life_stage"]) if d.get("life_stage") in STAGES
                          else None, horizontal=True)
    a, b, c = st.columns(3)
    age = a.number_input("Age", 18, 70, int(d["age"]))
    dependants = b.number_input("People who depend on your income", 0, 10, int(d["dependants"]))
    years_of_support = c.number_input("Years they would need support", 0, 40,
                                      int(d["years_of_support"]))
    a, b, c, e = st.columns(4)
    citizen = a.toggle("Singapore citizen", d["citizen"])
    married = b.toggle("Married or buying with a partner", d["married"])
    owns_property = c.toggle("I own a home", d["owns_property"])
    first_timer = e.toggle("Never had a housing subsidy", d["first_timer"])

    st.subheader("Income and spending")
    a, b, c, e = st.columns(4)
    monthly_income = a.number_input(
        "Monthly take-home pay ($)" if net else "Monthly salary, before CPF ($)",
        0, 50_000, shown("monthly_income"), 100)
    partner_income = b.number_input(
        "Partner's take-home pay ($)" if net else "Partner's salary, before CPF ($)",
        0, 50_000, shown("partner_income"), 100,
                                    help="Only used if you are married or buying with a partner.")
    annual_bonus = c.number_input("Yearly bonus ($)", 0, 500_000, int(d["annual_bonus"]), 500)
    has_breakdown = bool(d.get("spending"))
    monthly_expenses = e.number_input(
        "Monthly spending ($)", 0, 50_000, int(d["monthly_expenses"]), 100,
        disabled=has_breakdown,
        help="Added up from your categories. Change them on the Spending page."
        if has_breakdown else None)

    st.subheader("Savings, CPF and debts")
    a, b, c, e = st.columns(4)
    cash_savings = a.number_input("Cash savings ($)", 0, 5_000_000, int(d["cash_savings"]), 1_000)
    investments = b.number_input("Investments ($)", 0, 10_000_000, int(d["investments"]), 1_000)
    debts = c.number_input("Loans, including mortgage ($)", 0, 5_000_000, int(d["debts"]), 1_000)
    oa_housing = e.number_input("CPF used for mortgage each month ($)", 0, 10_000,
                                int(d["oa_housing_monthly"]), 100)
    a, b, c = st.columns(3)
    cpf_oa = a.number_input("CPF Ordinary Account ($)", 0, 2_000_000, int(d["cpf_oa"]), 1_000)
    cpf_sa = b.number_input("CPF Special Account ($)", 0, 2_000_000, int(d["cpf_sa"]), 1_000,
                            help="If you are over 55, enter your Retirement Account balance.")
    cpf_ma = c.number_input("CPF MediSave Account ($)", 0, 200_000, int(d["cpf_ma"]), 1_000)

    st.subheader("Insurance you already have")
    a, b, c = st.columns(3)
    cover_death = a.number_input("Death and disability cover ($)", 0, 10_000_000, int(d["cover_death"]), 10_000)
    cover_ci = b.number_input("Critical illness cover ($)", 0, 5_000_000, int(d["cover_ci"]), 10_000)
    has_shield = c.toggle("Integrated Shield Plan", d["has_shield_plan"])

    st.subheader("How you feel about risk")
    answers = []
    for col, (question, options), default in zip(st.columns(5), RISK_QUESTIONS, d["risk_answers"]):
        choice = col.selectbox(question, options, index=default - 1)
        answers.append(options.index(choice) + 1)

    if st.form_submit_button("Save profile", type="primary"):
        if net:     # stored before CPF, like every other salary in the app
            monthly_income = cpf.gross_from_take_home(int(age), monthly_income)
            partner_income = cpf.gross_from_take_home(int(age), partner_income)
        d.update(
            life_stage=life_stage or "", salary_basis=basis,
            age=int(age), citizen=citizen, married=married, dependants=int(dependants),
            years_of_support=int(years_of_support) if dependants else 0,
            owns_property=owns_property, first_timer=first_timer,
            monthly_income=monthly_income, partner_income=partner_income,
            annual_bonus=annual_bonus, monthly_expenses=monthly_expenses,
            cash_savings=cash_savings, investments=investments, cpf_oa=cpf_oa, cpf_sa=cpf_sa,
            cpf_ma=cpf_ma, debts=debts, oa_housing_monthly=oa_housing,
            cover_death=cover_death, cover_ci=cover_ci, has_shield_plan=has_shield,
            risk_answers=answers)
        s["profile_confirmed"] = True
        s["profile_updated"] = today().isoformat()
        persist()
        st.session_state["flash_profile"] = True
        st.rerun()

if st.session_state.pop("flash_profile", False):
    st.success("Profile saved. Every page now uses these figures.", icon=":material/check_circle:")

st.subheader("Your data")
st.markdown(storage_note())

a, b, c = st.columns(3)
a.download_button("Download my plan", json.dumps(s, indent=2), "my_plan.json", "application/json")
uploaded = b.file_uploader("Restore a plan", type="json", label_visibility="collapsed")
if uploaded and b.button("Restore this file"):
    try:
        st.session_state["state"] = {**store.empty(), **json.load(uploaded)}
        persist()
        st.rerun()
    except ValueError:
        b.error("That file is not a saved plan.")
with c.popover("Delete my account" if auth_enabled() else "Start again"):
    st.markdown("This permanently deletes your account, profile, goals and check-ins, "
                "and signs you out." if auth_enabled()
                else "This permanently removes your profile, goals and check-ins.")
    if st.button("Delete everything", type="primary"):
        if auth_enabled():
            get_store().delete_account(current_user())
            sign_out()
        get_store().delete(current_user())
        st.session_state["state"] = store.empty()
        st.rerun()
