"""Shown to visitors who haven't signed in, when sign-in is switched on."""

import streamlit as st

from views.common import DISCLAIMER

st.title("Replacing My FA")
st.markdown(
    "A financial adviser starts by getting to know you: your situation, your money and "
    "what you want from life. So does this app, except it shows its working and earns "
    "no commission."
)
st.markdown("Sign in to keep your plan between visits. Only you can see what you enter, "
            "and you can download or delete it at any time.")
if st.button("Sign in with Google", type="primary", icon=":material/login:"):
    st.login()
st.caption(DISCLAIMER)
