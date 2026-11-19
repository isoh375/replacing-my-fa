"""Shown to visitors who haven't signed in, when accounts are switched on."""

import streamlit as st

from fa import accounts
from views.common import DISCLAIMER, get_store

st.title("Replacing My FA")
st.markdown(
    "A financial adviser starts by getting to know you: your situation, your money and "
    "what you want from life. So does this app, except it shows its working and earns "
    "no commission."
)

sign_in_tab, sign_up_tab = st.tabs(["Sign in", "Create an account"])


def start(user: str) -> None:
    st.session_state["account"] = {"id": user, "email": get_store().email_of(user)}
    st.rerun()


with sign_in_tab:
    with st.form("sign_in"):
        email = st.text_input("Email", autocomplete="email")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        if st.form_submit_button("Sign in", type="primary"):
            try:
                start(accounts.sign_in(get_store(), email, password))
            except accounts.AccountError as e:
                st.error(str(e))

with sign_up_tab:
    with st.form("sign_up"):
        email = st.text_input("Email", autocomplete="email", key="new_email")
        password = st.text_input("Password", type="password", autocomplete="new-password",
                                 help=f"At least {accounts.MIN_PASSWORD} characters.",
                                 key="new_password")
        if st.form_submit_button("Create account", type="primary"):
            try:
                start(accounts.sign_up(get_store(), email, password))
            except accounts.AccountError as e:
                st.error(str(e))

st.caption("Your plan is saved to your account, which only you can open. Your password is "
           "stored only as a one-way hash, and you can download or delete everything at any "
           "time. There is no password reset yet, so keep your password somewhere safe.")
st.caption(DISCLAIMER)
