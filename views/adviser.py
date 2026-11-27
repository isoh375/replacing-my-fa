"""Your adviser: ask about the plan, or say what has changed and accept the updates it proposes."""

import streamlit as st

from views import chat

st.title("Your adviser")
st.markdown("Ask about your plan, or say what has changed. The adviser proposes updates for "
            "you to accept, and the app works out every figure.")
chat.run(setting_up=False)
