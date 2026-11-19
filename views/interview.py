"""The guided interview shown on the Goals page. The rules live in fa/discovery.py."""

import streamlit as st

from fa import cpf
from fa import discovery as d
from fa import store
from fa.invest import RISK_QUESTIONS
from fa.spending import CATEGORIES
from views.common import md, persist, sgd, state, today

REVIEW = len(d.STEPS)


def start() -> None:
    for key in [k for k in st.session_state if k.startswith("iv_")]:
        del st.session_state[key]
    s = state()
    st.session_state["interview"] = {
        "step": 0, "answers": d.initial_answers(s["profile"], s["profile_confirmed"])}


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


def run(current) -> None:
    interview = st.session_state["interview"]
    answers, step = interview["answers"], interview["step"]

    def key(name):
        """Widget key for an answer. Answers are kept outside the widgets, because
        Streamlit forgets the value of a widget that isn't on screen."""
        k = f"iv_{name}"
        if k not in st.session_state:
            st.session_state[k] = answers.get(name, d.DEFAULTS.get(name))
        return k

    def keep(name):
        answers[name] = st.session_state[f"iv_{name}"]
        return answers[name]

    def money(container, label, name, step=100, help=None):
        container.number_input(label, 0, 100_000_000, step=step, key=key(name),
                               placeholder="0", help=help)
        return keep(name)

    def choice(label, options, name, labels=None, horizontal=False, container=st):
        container.radio(label, options, key=key(name), horizontal=horizontal,
                        format_func=(labels.get if isinstance(labels, dict) else labels)
                        if labels else str)
        return keep(name)

    title = d.STEPS[step][0] if step < REVIEW else "Your goals"
    st.progress((step + 1) / (REVIEW + 1), text=f"Step {step + 1} of {REVIEW + 1}: {title}")
    if step < REVIEW:
        st.subheader(title)
        st.markdown(d.STEPS[step][1])

    if step == 0:
        st.number_input("How old are you?", 18, 70, step=1, key=key("age"),
                        placeholder="Your age")
        keep("age")
        choice("Are you a Singapore citizen?", [True, False], "citizen",
               lambda v: "Yes" if v else "No, a permanent resident or foreigner",
               horizontal=True)
        choice("Which describes you best?", list(d.SITUATIONS), "situation", d.SITUATIONS)
        st.radio("Which stage of life are you in?", list(d.STAGES), index=None,
                 format_func=lambda k: d.STAGES[k].label,
                 captions=[s.hint for s in d.STAGES.values()], key=key("life_stage"),
                 help="This shapes which goals the app suggests and what it tells you to focus on.")
        keep("life_stage")
        owns = choice("Do you own a home?", [False, True], "owns_property",
                      lambda v: "Yes" if v else "No", horizontal=True)
        if not owns:
            choice("Have you bought a subsidised flat or had a housing grant before?",
                   [True, False], "first_timer", lambda v: "No, never" if v else "Yes",
                   horizontal=True)
            st.caption("First-timers get the largest HDB grants.")

    elif step == 1:
        partner = answers["situation"] == "partner"
        st.markdown("**Income**")
        net = choice("How would you like to give your salary?", list(d.SALARY_BASES),
                     "salary_basis", d.SALARY_BASES, horizontal=True) == "net"
        a, b = st.columns(2)
        money(a, "Monthly take-home pay, after CPF ($)" if net else "Monthly salary, before CPF ($)",
              "monthly_income",
              help="What lands in your bank each month, without the bonus. The app works out "
                   "the salary before CPF." if net else "The gross figure on your payslip.")
        money(b, "Yearly bonus ($)", "annual_bonus", 500, "Leave blank if you don't get one.")
        if partner:
            money(a, "Your partner's monthly take-home pay ($)" if net
                  else "Your partner's monthly salary, before CPF ($)", "partner_income",
                  help="Used for HDB income ceilings and grants.")
        if net and answers["monthly_income"] and answers["age"]:
            st.caption(md(f"That is a salary of about "
                          f"{sgd(cpf.gross_from_take_home(answers['age'], answers['monthly_income']))} "
                          "a month before CPF."))

        st.markdown("**Spending in a typical month**")
        mode = choice("How would you like to give it?", ["breakdown", "total"], "spend_mode",
                      {"breakdown": "By category, so I can see where I could spend less",
                       "total": "Just the total"}, horizontal=True)
        if mode == "total":
            money(st, "Total monthly spending ($)", "monthly_expenses",
                  help="Everything: rent, food, transport, subscriptions, allowance to family.")
        else:
            st.caption("Rough figures are fine; leave blank anything you don't spend on. "
                       "Your bank app's spending summary is a good place to look.")
            for kind, heading in (("need", "Needs"), ("want", "Wants")):
                st.markdown(f"*{heading}*")
                keys = [k for k, cat in CATEGORIES.items() if cat.kind == kind]
                for row in range(0, len(keys), 4):
                    for col, k in zip(st.columns(4), keys[row:row + 4]):
                        money(col, f"{CATEGORIES[k].label} ($)", f"spend_{k}", 50,
                              CATEGORIES[k].help)
            total = sum(d.spending_answers(answers).values())
            answers["monthly_expenses"] = total or None
            st.markdown(md(f"**Total: {sgd(total)} a month**"))

        st.markdown("**Savings and investments**")
        a, b, c = st.columns(3)
        money(a, "Cash savings ($)", "cash_savings", 1_000,
              "Bank accounts, Singapore Savings Bonds and T-bills.")
        money(b, "Investments ($)", "investments", 1_000,
              "Shares, funds, ETFs and robo-advisers. Not CPF.")
        money(c, "Invested each month now ($)", "monthly_investment", 50)

        if answers["owns_property"]:
            a, b = st.columns(2)
            money(a, "Home loan still owed ($)", "home_loan", 10_000)
            money(b, "CPF used for the loan each month ($)", "oa_housing_monthly")

        st.markdown("**CPF**")
        st.checkbox("I don't know my CPF balances. Estimate them from my age and salary.",
                    key=key("cpf_estimate"))
        if keep("cpf_estimate"):
            if answers["age"] and answers["monthly_income"]:
                gross = (cpf.gross_from_take_home(answers["age"], answers["monthly_income"])
                         if answers["salary_basis"] == "net" else answers["monthly_income"])
                e = d.estimate_cpf(answers["age"], gross, answers["annual_bonus"] or 0)
                st.caption(md(f"Estimate: Ordinary {sgd(e['cpf_oa'])}, Special "
                              f"{sgd(e['cpf_sa'])}, MediSave {sgd(e['cpf_ma'])}. Your real "
                              "balances are in the CPF app; you can enter them later."))
        else:
            a, b, c = st.columns(3)
            money(a, "Ordinary Account ($)", "cpf_oa", 1_000)
            money(b, "Retirement Account ($)" if (answers["age"] or 0) >= 55
                  else "Special Account ($)", "cpf_sa", 1_000)
            money(c, "MediSave Account ($)", "cpf_ma", 1_000)
            st.caption("Find these in the CPF app or at cpf.gov.sg after logging in with Singpass.")

    elif step == 2:
        cash, spend = answers["cash_savings"] or 0, answers["monthly_expenses"] or 0
        if spend:
            st.info(md(f"Your cash savings would pay your bills for about "
                       f"{cash / spend:.1f} months if your income stopped."),
                    icon=":material/savings:")

        dependants = choice("Does anyone rely on your income, such as a child, a partner "
                            "or a parent?", list(d.DEPENDANTS), "dependants", d.DEPENDANTS)
        if dependants == "now":
            a, b = st.columns(2)
            a.number_input("How many people?", 1, 10, key=key("dependants_count"))
            b.number_input("For roughly how many more years?", 1, 40, key=key("support_years"))
            keep("dependants_count"), keep("support_years")

        st.markdown("**Insurance you already have**")
        a, b = st.columns(2)
        money(a, "Cover if you die or are permanently disabled ($)", "cover_death", 10_000,
              "Add up term, whole life and group policies from work. Leave blank if none.")
        money(b, "Cover for critical illness ($)", "cover_ci", 10_000,
              "The lump sum paid if you are diagnosed with, for example, cancer.")
        choice("Do you have an Integrated Shield Plan on top of MediShield Life?",
               [False, True], "has_shield_plan",
               lambda v: "Yes" if v else "No, or I'm not sure", horizontal=True)

        debt = choice("Do you owe money on anything other than a home?",
                      list(d.DEBT), "debt", d.DEBT)
        if debt != "none":
            st.number_input("About how much in total ($)?", 0, 1_000_000, step=1_000,
                            key=key("debt_amount"))
            keep("debt_amount")

    elif step == 3:
        st.pills("Which of these do you expect in the next five years? Pick any that apply.",
                 list(d.EVENTS), format_func=d.EVENTS.get, selection_mode="multi",
                 key=key("events"))
        events = keep("events")
        if (stage := d.STAGES.get(answers["life_stage"])) and stage.events:
            st.caption(f"People who are {stage.label.lower()} often plan for: "
                       + ", ".join(d.EVENTS[k].lower() for k in stage.events) + ".")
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

    elif step == 4:
        age = answers["age"]
        k = key("retire_age")
        st.session_state[k] = min(75, max(age + 1, st.session_state[k]))
        st.slider("At what age would you like working to become a choice?", age + 1, 75, key=k)
        keep("retire_age")
        st.radio("What kind of life would you want then?", list(d.LIFESTYLES),
                 captions=[md(f"About {sgd(v)} a month in today's money")
                           for v in d.LIFESTYLES.values()],
                 key=key("lifestyle"), horizontal=True)
        keep("lifestyle")
        st.caption("These are starting points; you can set an exact figure afterwards.")

        st.markdown("**How you handle risk**")
        for i, (question, options) in enumerate(RISK_QUESTIONS):
            choice(question, [1, 2, 3, 4], f"risk_{i}",
                   lambda v, options=options: options[v - 1], horizontal=True)

    elif step == 5:
        st.toggle("Once everything above is covered, I want spare money to keep growing",
                  key=key("wealth"))
        keep("wealth")
        st.text_area("Is there anything else you want your money to do? (optional)",
                     key=key("extra_text"), height=90,
                     placeholder="In your own words, for example: support my parents with "
                                 "$20k for their renovation in 3 years")
        keep("extra_text")

    else:
        p = d.profile_from_answers(answers, state()["profile"])
        drafts = d.goals_from_answers(answers, p, today())

        st.subheader("Here is what I heard")
        if stage := d.STAGES.get(p.life_stage):
            st.info(f"**{stage.label}.** {stage.focus}", icon=":material/timeline:")
        with st.container(border=True):
            st.markdown("**About you**, saved to your Profile page")
            a, b, c, e = st.columns(4)
            a.metric("Monthly salary, before CPF", sgd(p.monthly_income),
                     help=md(f"About {sgd(cpf.take_home(p.age, p.monthly_income))} a month after CPF."))
            b.metric("Monthly spending", sgd(p.monthly_expenses))
            c.metric("Cash and investments", sgd(p.liquid_assets))
            e.metric("CPF", sgd(p.cpf_total))

        st.markdown("**Your goals**, in the order they should be funded. Untick any you "
                    "don't want. The amounts are first estimates you can change afterwards.")
        chosen = []
        for i, g in enumerate(drafts):
            with st.container(border=True):
                note = " (updates your existing goal)" if d.replaces(g, current) else ""
                if st.checkbox(f"**{g.name}**: {md(_summary(g))}{note}", True, key=f"iv_pick_{i}"):
                    chosen.append(g)
                st.caption(md(g.details["why"]))

    back, forward, cancel, _ = st.columns([1, 1.6, 1, 4])
    if step > 0 and back.button("Back"):
        interview["step"] -= 1
        st.rerun()
    if step < REVIEW:
        if forward.button("Next" if step < REVIEW - 1 else "See my goals", type="primary"):
            if gaps := d.missing(step, answers):
                st.error("Please fill in " + " and ".join(gaps) + " to carry on.")
            else:
                interview["step"] += 1
                st.rerun()
    elif forward.button("Save my plan", type="primary"):
        s = state()
        first_time = not s["profile_confirmed"]
        d.apply_to_profile(answers, s["profile"])
        s["profile_confirmed"] = True
        s["profile_updated"] = today().isoformat()
        goals, added, updated = d.merge(current, chosen)
        store.set_goals(s, goals)
        # The balances just given double as this month's check-in on the Tracker.
        store.record_snapshot(s, today())
        persist()
        if first_time:
            st.session_state["flash"] = (
                "Your plan is ready. Everything you entered is on the Profile, Spending "
                "and Goals pages, where you can change it at any time.")
        else:
            plural = lambda n, word: f"{n} {word}" + ("" if n == 1 else "s")
            parts = [f"added {plural(added, 'goal')}" if added else "",
                     f"updated {plural(updated, 'goal')}" if updated else "",
                     "saved your profile"]
            st.session_state["flash"] = ", ".join(x for x in parts if x).capitalize() + "."
        _finish()
        st.rerun()
    if (current or state()["profile_confirmed"]) and cancel.button("Cancel"):
        _finish()
        st.rerun()
