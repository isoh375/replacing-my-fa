"""The guided goal interview shown on the Goals page. See fa/discovery.py."""

import streamlit as st

from fa import discovery as d
from fa.goals import ONE_ONLY
from views.common import md, persist, save_goals, sgd, state, today

REVIEW = len(d.LAYERS)


def start() -> None:
    st.session_state["interview"] = {"step": 0, "answers": {}}


def _finish() -> None:
    for key in [k for k in st.session_state if k.startswith("iv_")]:
        del st.session_state[key]
    del st.session_state["interview"]


def _summary(g) -> str:
    if g.kind == "retirement":
        return f"at {g.details['retire_age']}, on {sgd(g.details['income'])} a month"
    if g.kind == "protect":
        return "insurance for the people who rely on you"
    return f"{sgd(g.target)} by {g.year}"


def run(p, current) -> None:
    interview = st.session_state["interview"]
    answers, step = interview["answers"], interview["step"]

    def key(name):
        """Widget key for an answer, restored from earlier answers when revisited."""
        k = f"iv_{name}"
        if k not in st.session_state:
            st.session_state[k] = answers.get(name, d.DEFAULTS[name])
        return k

    def keep(name):
        answers[name] = st.session_state[f"iv_{name}"]
        return answers[name]

    title = d.LAYERS[step][0] if step < REVIEW else "Your goals"
    st.progress((step + 1) / (REVIEW + 1), text=f"Step {step + 1} of {REVIEW + 1}: {title}")

    if step < REVIEW:
        st.subheader(title)
        st.markdown(d.LAYERS[step][1])

    if step == 0:
        st.radio("If your income stopped tomorrow, how long could your savings pay the bills?",
                 range(len(d.RUNWAY)), format_func=lambda i: d.RUNWAY[i], key=key("runway"))
        keep("runway")

        st.radio("Does anyone rely on your income, such as a child, a partner or a parent?",
                 list(d.DEPENDANTS), format_func=d.DEPENDANTS.get, key=key("dependants"))
        if keep("dependants") == "now":
            a, b = st.columns(2)
            a.number_input("How many people?", 1, 10, key=key("dependants_count"))
            b.number_input("For roughly how many more years?", 1, 40, key=key("support_years"))
            keep("dependants_count"), keep("support_years")

        st.radio("Do you owe money on anything other than a home?",
                 list(d.DEBT), format_func=d.DEBT.get, key=key("debt"))
        if keep("debt") != "none":
            st.number_input("About how much in total ($)?", 0, 1_000_000, step=1_000,
                            key=key("debt_amount"))
            keep("debt_amount")

    elif step == 1:
        st.pills("Which of these do you expect in the next five years? Pick any that apply.",
                 list(d.EVENTS), format_func=d.EVENTS.get, selection_mode="multi",
                 key=key("events"))
        events = keep("events")
        if not events:
            st.caption("Nothing planned is a fine answer. Carry on to the next step.")
        if "wedding" in events:
            a, b = st.columns(2)
            a.slider("Getting married: in how many years?", 1, 5, key=key("wedding_years"))
            b.number_input("Rough budget for the wedding ($)", 0, 500_000, step=1_000,
                           key=key("wedding_amount"),
                           help="The starting figure is only a placeholder. Use what you "
                                "expect to pay yourselves, after any help from family.")
            keep("wedding_years"), keep("wedding_amount")
        if "home" in events:
            a, b = st.columns(2)
            a.slider("Buying a home: in how many years?", 1, 5, key=key("home_years"))
            b.number_input("Rough price of the home ($)", 100_000, 3_000_000, step=10_000,
                           key=key("home_price"),
                           help="If you don't know yet, leave the starting figure. You only "
                                "need to save the part a loan won't cover; the app works that out.")
            keep("home_years"), keep("home_price")
        if "child" in events:
            st.slider("Having a child: in how many years?", 1, 5, key=key("child_years"))
            keep("child_years")
            st.caption("This adds a goal for their education and one to protect them.")
        if "purchase" in events:
            a, b, c = st.columns(3)
            a.text_input("What is the purchase or trip?", key=key("purchase_name"),
                         placeholder="A car, a honeymoon, a course")
            b.slider("In how many years?", 1, 5, key=key("purchase_years"))
            c.number_input("Rough cost ($)", 0, 1_000_000, step=1_000, key=key("purchase_amount"))
            keep("purchase_name"), keep("purchase_years"), keep("purchase_amount")

    elif step == 2:
        k = key("retire_age")
        st.session_state[k] = max(p.age + 1, st.session_state[k])
        st.slider("At what age would you like working to become a choice?",
                  p.age + 1, 75, key=k)
        keep("retire_age")
        st.radio("What kind of life would you want then?", list(d.LIFESTYLES),
                 captions=[f"About {sgd(v)} a month in today's money".replace("$", "\\$")
                           for v in d.LIFESTYLES.values()],
                 key=key("lifestyle"), horizontal=True)
        keep("lifestyle")
        st.caption("These three levels are starting points; you can set an exact figure "
                   "afterwards. Rent or a mortgage still running in retirement would add to them.")

    elif step == 3:
        st.toggle("Once everything above is covered, I want spare money to keep growing",
                  key=key("wealth"))
        keep("wealth")
        st.text_area("Is there anything else you want your money to do? (optional)",
                     key=key("extra_text"), height=90,
                     placeholder="In your own words, for example: support my parents with "
                                 "$20k for their renovation in 3 years")
        keep("extra_text")

    else:
        have = {g.kind for g in current}
        drafts = [g for g in d.goals_from_answers(answers, p, today())
                  if not (g.kind in ONE_ONLY | {"home"} and g.kind in have)]
        st.subheader("Here is what I heard")
        if not drafts:
            st.markdown("Nothing new to add: your existing goals already cover these answers.")
        else:
            st.markdown("These are in the order they should be funded. Untick any you "
                        "don't want. The amounts are first estimates you can change afterwards.")
        chosen = []
        for i, g in enumerate(drafts):
            with st.container(border=True):
                if st.checkbox(f"**{g.name}**: {md(_summary(g))}", True, key=f"iv_pick_{i}"):
                    chosen.append(g)
                st.caption(md(g.details["why"]))

    back, forward, cancel, _ = st.columns([1, 1.6, 1, 4])
    if step > 0 and back.button("Back"):
        interview["step"] -= 1
        st.rerun()
    if step < REVIEW:
        if forward.button("Next" if step < REVIEW - 1 else "See my goals", type="primary"):
            interview["step"] += 1
            st.rerun()
    elif forward.button("Add these goals" if drafts else "Done", type="primary"):
        d.apply_to_profile(answers, state()["profile"])
        save_goals(current + chosen)
        persist()
        if chosen:
            st.session_state["flash"] = (
                f"Added {len(chosen)} goals. Next, open Your plan to see what each one takes.")
        _finish()
        st.rerun()
    if current and cancel.button("Cancel"):
        _finish()
        st.rerun()
