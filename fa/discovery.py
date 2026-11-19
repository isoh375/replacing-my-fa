"""The goal interview: questions about someone's life, turned into a profile and goals.

Most people cannot list their financial goals when asked cold, so the app
never asks "what are your goals?". It first finds out where the person
stands, then asks about their life in four layers, following the financial
planning pyramid from the base up:

    Where you stand    who you are and your money today (the fact-find)
    1. Safety net      what happens if something goes wrong
    2. Next five years the life events already on the horizon
    3. Later life      when work becomes optional, on how much, and how much
                       investment risk you can live with
    4. Extras          anything left over

Each layer is only worth building once the one below it holds, so the order
of the interview is also the order in which goals should be funded.

The interview also asks which stage of life the person is in. The stage
doesn't change any figure. It says what an adviser would focus on at that
stage, suggests the life events people at that stage usually plan for, adds
the goal the stage most calls for, and puts one stage-specific task on the
to-do list. Every
question has a small set of answers or a number, and maps to the profile or
to a goal by a fixed rule, so the same answers always produce the same plan
and each goal can say which answer it came from.
"""

from dataclasses import dataclass
from datetime import date

from . import constants as c
from . import cpf, needs
from .goals import ONE_ONLY, Goal, default_goal, draft_goals, home_target, housing_grant
from .invest import RISK_QUESTIONS
from .profile import ClientProfile
from .spending import CATEGORIES, clean

STEPS = [
    ("About you", "A few facts that decide which schemes and grants you can use."),
    ("Your money today", "Where you stand now. Rough figures are fine; you can correct "
                         "them later on the Profile page."),
    ("Safety net", "Before planning for anything good, check what happens if something "
                   "goes wrong. A plan with no safety net is undone by one bad month."),
    ("Next five years", "Big life events are easiest to pay for when you see them coming. "
                        "Money needed this soon is saved, not invested."),
    ("Later life", "Retirement is the one goal everybody has, and the one that rewards "
                   "starting early the most. How you feel about risk decides how that "
                   "money is invested."),
    ("Extras", "With the layers below in place, anything left can be put to work."),
]

SITUATIONS = {"single": "Single",
              "partner": "Married, engaged, or planning a home with a partner"}
DEPENDANTS = {"no": "No", "soon": "Not yet, but within five years", "now": "Yes"}
DEBT = {"none": "No", "cheap": "Yes, a study loan or similar low-interest loan",
        "costly": "Yes, credit cards or a personal loan"}
EVENTS = {"wedding": "Getting married", "home": "Buying a home",
          "child": "Having a child", "purchase": "A big purchase or trip"}
LIFESTYLES = {"Basic": 1_800, "Comfortable": 3_000, "Generous": 5_000}
SALARY_BASES = {"gross": "Before CPF, as on my payslip",
                "net": "Take-home, after CPF, as paid into my bank"}


@dataclass(frozen=True)
class Stage:
    label: str
    hint: str            # shown under the label when choosing
    focus: str           # what an adviser would concentrate on
    events: tuple        # life events people at this stage often plan for
    task: tuple          # (title, detail, page) added to the to-do list


STAGES = {
    "starting": Stage(
        "Starting out", "First jobs, first savings, living with family or renting",
        "Build an emergency fund, clear any expensive debt and start investing early. "
        "Time is your biggest advantage now: money invested in your twenties has the "
        "longest to grow.",
        ("purchase",),
        ("Make saving automatic",
         "Set up a standing instruction on payday that moves money to your goals and "
         "investments, so saving happens before spending.", "Your plan")),
    "settling": Stage(
        "Settling down", "A partner, a wedding or a first home on the horizon",
        "Most of your big costs arrive in the next few years. Save for the wedding and the "
        "home in cash or bonds, keep investing for retirement, and check your combined "
        "income against HDB's ceilings and grants.",
        ("wedding", "home"),
        ("Plan the big costs together",
         "If you share costs with a partner, agree who puts what towards the wedding and "
         "the home, and whether you will apply for a flat as a couple.", "Your plan")),
    "family": Stage(
        "Raising a family", "Children, or parents, who rely on your income",
        "Protect the people who rely on you first, with enough cover and an emergency fund "
        "of six months. Then save for education alongside retirement; don't pause "
        "retirement saving for it.",
        ("child", "home"),
        ("Check your cover and make a nomination",
         "Check your life and critical illness cover against what your family would need, "
         "and make a CPF nomination and a will so your savings go where you intend.", "Protection")),
    "established": Stage(
        "Established", "Earning the most you will, with costs settling down",
        "Your earning power is at its peak, so this is when retirement savings grow fastest "
        "and tax reliefs such as SRS and CPF cash top-ups are worth the most. Keep spare "
        "money working.",
        (),
        ("Use your tax reliefs",
         "With your income at its highest, SRS contributions and CPF cash top-ups save the "
         "most tax now. See which apply on the Schemes and news page.", "Schemes and news")),
    "nearing": Stage(
        "Nearing retirement", "Within about ten years of stopping work",
        "Shift from growing money to securing an income: clear debts before you stop, "
        "reduce investment risk as the date nears, and plan how your CPF Retirement "
        "Account and CPF LIFE will pay you.",
        (),
        ("Prepare for 55 and 65",
         "Check how much will be set aside in your Retirement Account at 55, and which "
         "CPF LIFE plan suits you before payouts start at 65.", "CPF and retirement")),
}


def stage_for_age(age: int) -> str:
    """A first guess at someone's stage, for profiles saved before the question existed."""
    return ("starting" if age < 28 else "settling" if age < 35 else "family" if age < 45
            else "established" if age < 55 else "nearing")

# Figures a new user is asked for. They start blank so nobody keeps an example by accident.
NUMBERS = ["age", "monthly_income", "partner_income", "annual_bonus", "monthly_expenses",
           "cash_savings", "investments", "monthly_investment", "home_loan",
           "oa_housing_monthly", "cpf_oa", "cpf_sa", "cpf_ma", "cover_death", "cover_ci"]
# Answers that must be given before moving on: step -> [(answer, label)]
REQUIRED = {0: [("age", "your age"), ("life_stage", "your stage of life")],
            1: [("monthly_income", "your monthly salary"),
                ("monthly_expenses", "your monthly spending"),
                ("cash_savings", "your cash savings")]}

DEFAULTS = {
    "citizen": True, "situation": "single", "life_stage": None, "salary_basis": "gross", "owns_property": False, "first_timer": True,
    "cpf_estimate": True, "has_shield_plan": False, "spend_mode": "breakdown",
    "dependants": "no", "dependants_count": 1, "support_years": 20,
    "debt": "none", "debt_amount": 10_000, "events": [],
    "wedding_years": 2, "wedding_amount": c.DEFAULT_WEDDING,
    "home_years": 4, "home_price": c.DEFAULT_FLAT_PRICE,
    "child_years": 3,
    "purchase_years": 2, "purchase_amount": c.DEFAULT_PURCHASE, "purchase_name": "",
    "retire_age": 63, "lifestyle": "Comfortable", "wealth": False, "extra_text": "",
    **{f"risk_{i}": answer for i, answer in enumerate(ClientProfile().risk_answers)},
}


def initial_answers(profile: dict, confirmed: bool) -> dict:
    """Starting answers: the saved profile if the user has one, blanks if not."""
    a = dict(DEFAULTS)
    if not confirmed:
        return {**a, **{name: None for name in NUMBERS + spend_keys()}}

    for name in NUMBERS + ["citizen", "owns_property", "first_timer", "has_shield_plan"]:
        if name in profile:
            a[name] = profile[name]
    for name in NUMBERS:
        if a.get(name) is not None:
            a[name] = int(round(a[name]))
    spending = clean(profile.get("spending", {}))
    for k in CATEGORIES:
        a[f"spend_{k}"] = int(round(spending[k])) if k in spending else None
    a["spend_mode"] = "breakdown" if spending else "total"
    a["situation"] = "partner" if profile["married"] else "single"
    a["life_stage"] = profile.get("life_stage") or stage_for_age(int(profile["age"]))
    a["salary_basis"] = "net" if profile.get("salary_basis") == "net" else "gross"
    if a["salary_basis"] == "net":       # show salaries the way the user gave them
        for name in ("monthly_income", "partner_income"):
            if a.get(name) is not None:
                a[name] = int(round(cpf.take_home(int(profile["age"]), profile[name])))
    a["cpf_estimate"] = False
    a["home_loan"] = int(profile["debts"]) if profile["owns_property"] else 0
    if profile["dependants"]:
        a.update(dependants="now", dependants_count=profile["dependants"],
                 support_years=profile["years_of_support"] or 20)
    a["retire_age"] = profile["retire_age"]
    for i, answer in enumerate(profile["risk_answers"]):
        a[f"risk_{i}"] = answer
    return a


def spend_keys() -> list[str]:
    return [f"spend_{k}" for k in CATEGORIES]


def spending_answers(answers: dict) -> dict:
    """The category amounts given in the interview."""
    return clean({k: answers.get(f"spend_{k}") for k in CATEGORIES})


def missing(step: int, answers: dict) -> list[str]:
    return [label for name, label in REQUIRED.get(step, []) if answers.get(name) is None]


def estimate_cpf(age: int, monthly_income: float, annual_bonus: float = 0) -> dict:
    """Rough CPF balances for someone who has earned this salary since 24, with
    3% yearly raises along the way. Used when the user doesn't know their balances."""
    start = 24
    if age <= start or monthly_income <= 0:
        return {"cpf_oa": 0.0, "cpf_sa": 0.0, "cpf_ma": 0.0}
    years = age - start
    scale = 1.03 ** years
    df = cpf.project(start, monthly_income / scale, 0, 0, 0,
                     annual_bonus=annual_bonus / scale, end_age=age)
    last = df.iloc[-1]
    sa = last["RA"] if age >= 55 else last["SA"]   # the SA field holds the RA from 55
    return {"cpf_oa": float(last["OA"]), "cpf_sa": float(sa), "cpf_ma": float(last["MA"])}


def apply_to_profile(answers: dict, profile: dict) -> None:
    """Write everything the interview learned into the saved profile."""
    a = {**DEFAULTS, **answers}
    n = lambda name: a.get(name) or 0
    partner = a["situation"] == "partner"
    owns = a["owns_property"]
    age = int(n("age")) or profile["age"]
    net = a["salary_basis"] == "net"
    gross = lambda name: cpf.gross_from_take_home(age, n(name)) if net else n(name)
    profile.update(
        age=age, citizen=a["citizen"], married=partner, owns_property=owns,
        first_timer=a["first_timer"] and not owns,
        life_stage=a["life_stage"] if a["life_stage"] in STAGES else "",
        salary_basis="net" if net else "gross",
        monthly_income=gross("monthly_income"),
        partner_income=gross("partner_income") if partner else 0,
        annual_bonus=n("annual_bonus"), monthly_expenses=n("monthly_expenses"),
        cash_savings=n("cash_savings"), investments=n("investments"),
        monthly_investment=n("monthly_investment"),
        oa_housing_monthly=n("oa_housing_monthly") if owns else 0,
        debts=(n("home_loan") if owns else 0) + (n("debt_amount") if a["debt"] != "none" else 0),
        dependants=a["dependants_count"] if a["dependants"] == "now" else 0,
        years_of_support=a["support_years"] if a["dependants"] == "now" else 0,
        cover_death=n("cover_death"), cover_ci=n("cover_ci"),
        has_shield_plan=a["has_shield_plan"],
        retire_age=max(age + 1, a["retire_age"]), retirement_income=LIFESTYLES[a["lifestyle"]],
        risk_answers=[a[f"risk_{i}"] for i in range(len(RISK_QUESTIONS))],
    )
    spending = spending_answers(a) if a["spend_mode"] == "breakdown" else {}
    profile["spending"] = spending
    if spending:     # otherwise the total given stands
        profile["monthly_expenses"] = sum(spending.values())
    if a["cpf_estimate"]:
        profile.update(estimate_cpf(age, profile["monthly_income"], n("annual_bonus")))
    else:
        profile.update(cpf_oa=n("cpf_oa"), cpf_sa=n("cpf_sa"), cpf_ma=n("cpf_ma"))


def profile_from_answers(answers: dict, base: dict) -> ClientProfile:
    """The profile these answers would give, without saving it."""
    profile = dict(base)
    apply_to_profile(answers, profile)
    fields = ClientProfile.__dataclass_fields__
    return ClientProfile(**{k: v for k, v in profile.items() if k in fields})


def goals_from_answers(answers: dict, p: ClientProfile, today: date) -> list[Goal]:
    """Draft goals in funding order, each carrying the answer it came from.
    `p` should be the profile built from the same answers."""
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
    fund = needs.emergency_fund(p)
    if p.cash_savings < fund.need:
        months = p.cash_savings / p.monthly_expenses if p.monthly_expenses else 0
        target = c.EMERGENCY_FUND_MONTHS[1] if p.dependants else c.EMERGENCY_FUND_MONTHS[0]
        add("emergency", f"Your cash savings of ${p.cash_savings:,.0f} would pay your bills "
                         f"for {months:.1f} months; the guideline for you is {target}.")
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
    elif a["life_stage"] == "established":
        add("wealth", "You said you are established, earning the most you will. Money left "
                      "over once your other goals are covered is worth keeping invested.")
    have = {g.kind for g in out}
    for goal in draft_goals(a["extra_text"] or "", p, today):
        if goal.kind not in have or goal.kind == "purchase":
            goal.details["why"] = "You mentioned this in your own words."
            out.append(goal)
    return out


def replaces(goal: Goal, current: list[Goal]) -> bool:
    """True if this draft updates a goal the user already has rather than adding one."""
    return goal.kind in ONE_ONLY | {"home"} and any(g.kind == goal.kind for g in current)


def merge(current: list[Goal], chosen: list[Goal]) -> tuple[list[Goal], int, int]:
    """Add new goals and update existing ones of the same kind, keeping their
    progress. Returns (goals, number added, number updated)."""
    out, added, updated = list(current), 0, 0
    for draft in chosen:
        existing = next((g for g in out if g.kind == draft.kind), None) \
            if replaces(draft, current) else None
        if existing:
            existing.target, existing.year = draft.target, draft.year
            existing.details = {**existing.details, **draft.details}
            if draft.kind == "retirement":
                existing.monthly = draft.monthly
            updated += 1
        else:
            out.append(draft)
            added += 1
    return out, added, updated
