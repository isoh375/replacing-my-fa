"""Ask about your plan: plain-English answers from Claude, using the app's own figures."""

import streamlit as st

from fa import explain
from views.common import assessments, current_user, md, plan, today

st.title("Ask about your plan")
st.markdown("Ask anything about your plan. The answers are written by Claude, an AI model, "
            "using only the figures this app has worked out for you.")

if not explain.enabled():
    st.info("Explanations are switched off. To turn them on, set `ANTHROPIC_API_KEY` in the "
            "environment or in `.streamlit/secrets.toml`, then restart the app.",
            icon=":material/info:")
    st.stop()

history = st.session_state.setdefault("ask_history", [])

for m in history:
    with st.chat_message(m["role"]):
        st.markdown(md(m["content"]))

question = st.chat_input("For example: why is my home goal behind?", max_chars=explain.MAX_CHARS)
if not history and not question:
    cols = st.columns(2)
    for i, s in enumerate(explain.SUGGESTIONS):
        if cols[i % 2].button(s, key=f"suggest_{i}", width="stretch"):
            question = s

if question:
    with st.chat_message("user"):
        st.markdown(md(question))
    messages = explain.clean(history + [{"role": "user", "content": question}])
    if not explain.allowance.take(current_user()):
        st.warning("That's today's limit of questions. Please come back tomorrow.")
        st.stop()
    sheet = explain.facts(plan(), assessments(), today())
    with st.chat_message("assistant"):
        answer = st.write_stream(md(t) for t in explain.ask(sheet, messages))
    history += [{"role": "user", "content": question},
                {"role": "assistant", "content": answer.replace("\\$", "$")}]
    st.rerun()

if history and st.button("Start a new conversation", icon=":material/refresh:"):
    st.session_state["ask_history"] = []
    st.rerun()

st.caption("Your figures and goals are sent to Anthropic to write each answer; your email is "
           "not. Answers explain the app's plan and can be wrong, so check anything important "
           "on the page it comes from. This is not financial advice.")
