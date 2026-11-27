"""The adviser chat: talk it through with Claude, which proposes changes to the plan.

Used as a page of its own, and on the welcome page to set up a new plan. A proposal
is shown as a card; nothing is saved until Accept, and the last change can be undone.
"""

import streamlit as st

from fa import advisor, explain
from fa.edits import EditError
from views.common import current_user, md, persist, state, today

BADGE = {"accepted": ("Saved", "green"), "declined": ("Declined: nothing saved", "gray"),
         "superseded": ("Not answered: nothing saved", "gray"),
         "undone": ("Undone: nothing saved", "gray")}


def _decide(action, done: str) -> None:
    try:
        action()
    except EditError as e:
        st.session_state["chat_problem"] = str(e)
    else:
        persist()
        st.session_state["chat_notice"] = done
    st.rerun()


def _card(p: dict, can_undo: bool) -> None:
    with st.container(border=True):
        head, badge = st.columns([3, 1.4])
        head.markdown(f"**{md(p['summary'])}**")
        if p["status"] in BADGE:
            label, colour = BADGE[p["status"]]
            badge.badge(label, color=colour)
        st.markdown("\n".join(f"- {md(line)}" for line in p["lines"]))
        if p["effects"]:
            st.caption("What it does to your plan, worked out by the app")
            st.table({"": [e["label"] for e in p["effects"]],
                      "Now": [e["before"] or "" for e in p["effects"]],
                      "After": [e["after"] for e in p["effects"]]})
        s = state()
        if p["status"] == "pending":
            a, b, note = st.columns([1.6, 1, 2.4])
            if a.button("Accept and open my plan" if p["finish_setup"] else "Accept",
                        key=f"accept_{p['id']}", type="primary"):
                _decide(lambda: advisor.accept(s, p["id"], today()),
                        "Your plan is set up. Come back to Your adviser any time to change it."
                        if p["finish_setup"] else "Saved. Every page now shows the change.")
            if b.button("Decline", key=f"decline_{p['id']}"):
                _decide(lambda: advisor.decline(s, p["id"]), "")
            note.caption("Nothing changes until you accept.")
        elif p["status"] == "accepted" and can_undo:
            if st.button("Undo this change", key=f"undo_{p['id']}", icon=":material/undo:"):
                _decide(lambda: advisor.undo(s), "Undone. Your plan is back as it was.")


def run(setting_up: bool) -> None:
    if notice := st.session_state.pop("chat_notice", None):
        st.success(notice, icon=":material/check:")
    if not explain.enabled():
        st.info("The adviser is switched off. To turn it on, set `ANTHROPIC_API_KEY` in the "
                "environment or in `.streamlit/secrets.toml`, then restart the app.",
                icon=":material/info:")
        return

    s = state()
    messages = advisor.conversation(s)
    accepted = [m for m in messages if (m.get("proposal") or {}).get("status") == "accepted"]
    can_undo = advisor.can_undo(s)

    with st.chat_message("assistant"):
        st.markdown(md(advisor.GREETING if setting_up else advisor.WELCOME_BACK))
    for m in messages:
        with st.chat_message(m["role"]):
            if m["content"]:
                (st.error if m.get("error") else st.markdown)(md(m["content"]))
            if p := m.get("proposal"):
                _card(p, bool(can_undo and accepted and m is accepted[-1]))

    if problem := st.session_state.pop("chat_problem", None):
        st.warning(problem)

    text = st.chat_input("For example: I'm 29, just engaged, and we want a BTO flat."
                         if setting_up else "For example: I got a pay rise to $6,000.",
                         max_chars=explain.MAX_CHARS)
    if not messages and not setting_up and not text:
        cols = st.columns(2)
        for i, s_ in enumerate(advisor.SUGGESTIONS):
            if cols[i % 2].button(s_, key=f"suggest_{i}", width="stretch"):
                text = s_

    if text and text.strip():
        with st.chat_message("user"):
            st.markdown(md(text))
        if not explain.allowance.take(current_user()):
            st.warning("That's today's limit of messages. Please come back tomorrow.")
            return
        with st.chat_message("assistant"):
            def pieces():
                for event in advisor.respond(s, text.strip(), today()):
                    if event["type"] in ("text", "error"):
                        yield md(event["text"])
            st.write_stream(pieces())
        persist()
        st.rerun()

    if messages and st.button("Start a new conversation", icon=":material/refresh:"):
        advisor.clear(s)
        persist()
        st.rerun()

    st.caption("What you write and your plan's figures are sent to Anthropic to write each "
               "reply; your email is not. The adviser can be wrong, so read each change "
               "before you accept it. This is a student project, not financial advice.")
