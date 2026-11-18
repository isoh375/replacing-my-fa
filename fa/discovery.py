"""The goal interview: questions about someone's life, turned into goals.

Most people cannot list their financial goals when asked cold, so the app
never asks "what are your goals?". It asks about their life in four layers,
following the financial planning pyramid from the base up:

    1. Safety net       what happens if something goes wrong
    2. Next five years  the life events already on the horizon
    3. Later life       when work becomes optional, and on how much
    4. Extras           anything left over

Each layer is only worth building once the one below it holds, so the order
of the interview is also the order in which goals should be funded. Every
question is about the person's life, has a small set of answers, and maps to
a goal by a fixed rule, so the same answers always produce the same plan and
each goal can say which answer it came from.
"""

from datetime import date

from . import constants as c
from .goals import Goal, default_goal, draft_goals, home_target, housing_grant
from .profile import ClientProfile

LAYERS = [
    ("Safety net", "Before planning for anything good, check what happens if something "
                   "goes wrong. A plan with no safety net is undone by one bad month."),
    ("Next five years", "Big life events are easiest to pay for when you see them coming. "
                        "Money needed this soon is saved, not invested."),
    ("Later life", "Retirement is the one goal everybody has, and the one that rewards "
                   "starting early the most."),
    ("Extras", "With the layers below in place, anything left can be put to work."),
]

RUNWAY = ["Less than a month", "One to three months", "Three to six months",
          "More than six months"]
DEPENDANTS = {"no": "No", "soon": "Not yet, but within five years", "now": "Yes"}
DEBT = {"none": "No", "cheap": "Yes, a study loan or similar low-interest loan",
        "costly": "Yes, credit cards or a personal loan"}
EVENTS = {"wedding": "Getting married", "home": "Buying a home",
          "child": "Having a child", "purchase": "A big purchase or trip"}
LIFESTYLES = {"Basic": 1_800, "Comfortable": 3_000, "Generous": 5_000}

DEFAULTS = {
    "runway": 1, "dependants": "no", "dependants_count": 1, "support_years": 20,
    "debt": "none", "debt_amount": 10_000, "events": [],
    "wedding_years": 2, "wedding_amount": c.DEFAULT_WEDDING,
    "home_years": 4, "home_price": c.DEFAULT_FLAT_PRICE,
    "child_years": 3,
    "purchase_years": 2, "purchase_amount": c.DEFAULT_PURCHASE, "purchase_name": "",
    "retire_age": 63, "lifestyle": "Comfortable", "wealth": False, "extra_text": "",
}


def apply_to_profile(answers: dict, profile: dict) -> None:
    """Facts learned in the interview that the calculators rely on."""
    a = {**DEFAULTS, **answers}
    if a["dependants"] == "now":
        profile["dependants"] = a["dependants_count"]
        profile["years_of_support"] = a["support_years"]
    if a["debt"] != "none":
        profile["debts"] = max(profile.get("debts", 0), a["debt_amount"])


def goals_from_answers(answers: dict, p: ClientProfile, today: date) -> list[Goal]:
    """Draft goals in funding order, each carrying the answer it came from."""
    a = {**DEFAULTS, **answers}
    y = today.year
    out = []

    def add(kind, why, **changes):
        goal = default_goal(kind, p, today)
        for key, value in changes.items():
            setattr(goal, key, value)
        goal.details["why"] = why
        out.append(goal)
        return goal

    # Layer 1: safety net
    if a["runway"] < len(RUNWAY) - 1:
        add("emergency", f"You said your savings would cover "
                         f"{RUNWAY[a['runway']].lower()} of bills if your income stopped.")
    has_child = "child" in a["events"]
    if a["dependants"] != "no" or has_child:
        why = {"now": "You said someone relies on your income.",
               "soon": "You said someone will rely on your income within five years."
               }.get(a["dependants"], "You plan to have a child, who will rely on your income.")
        add("protect", why)
    if a["debt"] != "none":
        costly = a["debt"] == "costly"
        add("debt", "You said you owe money on "
            + ("credit cards or a personal loan, which is expensive debt."
               if costly else "a low-interest loan."),
            target=a["debt_amount"], year=y + (2 if costly else 5))

    # Layer 2: next five years
    if "wedding" in a["events"]:
        add("wedding", f"You expect to get married in about {a['wedding_years']} years.",
            target=a["wedding_amount"], year=y + a["wedding_years"])
    if "home" in a["events"]:
        goal = add("home", f"You expect to buy a home in about {a['home_years']} years.",
                   year=y + a["home_years"])
        goal.details["price"] = a["home_price"]
        goal.target = home_target(a["home_price"], goal.details["renovation"], housing_grant(p))
    if has_child:
        add("education", f"You expect to have a child in about {a['child_years']} years; "
                         "university starts around 19 years after that.",
            year=y + a["child_years"] + 19)
    if "purchase" in a["events"]:
        add("purchase", "You have a big purchase or trip planned.",
            name=a["purchase_name"].strip() or "Big purchase or trip",
            target=a["purchase_amount"], year=y + a["purchase_years"])

    # Layer 3: later life
    age = max(p.age + 1, a["retire_age"])
    goal = add("retirement", f"You would like work to be optional at {age}, with a "
                             f"{a['lifestyle'].lower()} lifestyle.", year=y + age - p.age)
    goal.details.update(retire_age=age, income=LIFESTYLES[a["lifestyle"]])

    # Layer 4: extras
    if a["wealth"]:
        add("wealth", "You want spare money to keep growing once the rest is covered.")
    have = {g.kind for g in out}
    for goal in draft_goals(a["extra_text"], p, today):
        if goal.kind not in have or goal.kind == "purchase":
            goal.details["why"] = "You mentioned this in your own words."
            out.append(goal)
    return out
