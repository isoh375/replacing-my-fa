import json

import streamlit as st

from fa import store
from fa.invest import RISK_QUESTIONS
from views.common import persist, state, today

s = state()
d = s["profile"]

st.title("Profile")
st.markdown("The fact-find an adviser would take. Every figure in the app is worked out "
            "from these answers.")

with st.form("profile"):
    st.subheader("About you")
    a, b, c = st.columns(3)
    age = a.number_input("Age", 21, 60, int(d["age"]))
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
    monthly_income = a.number_input("Gross monthly salary ($)", 0, 50_000, int(d["monthly_income"]), 100)
    partner_income = b.number_input("Partner's monthly salary ($)", 0, 50_000,
                                    int(d["partner_income"]), 100,
                                    help="Only used if you are married or buying with a partner.")
    annual_bonus = c.number_input("Yearly bonus ($)", 0, 500_000, int(d["annual_bonus"]), 500)
    monthly_expenses = e.number_input("Monthly spending ($)", 0, 50_000, int(d["monthly_expenses"]), 100)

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
        d.update(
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
        persist()
        st.session_state["flash_profile"] = True
        st.rerun()

if st.session_state.pop("flash_profile", False):
    st.success("Profile saved. Every page now uses these figures.", icon=":material/check_circle:")

st.subheader("Your data")
if store.disk_enabled():
    st.markdown("Your profile, goals and check-ins are saved in `data/my_plan.json` on "
                "this computer. Nothing is sent anywhere.")
else:
    st.markdown("Your data lives only in this browser session. Download it to keep it.")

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
with c.popover("Start again"):
    st.markdown("This removes your profile, goals and check-ins.")
    if st.button("Delete everything", type="primary"):
        st.session_state["state"] = store.empty()
        persist()
        st.rerun()
