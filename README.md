# Replacing My FA

A Streamlit app that does the core jobs of a Singapore financial adviser (FA) for one
client: you fill in a fact-find, and it works out your protection gaps, projects your
CPF, plans your investments, and tells you which government schemes apply to you.

The name is a joke, but the point is serious. Most advisers in Singapore are paid by
commission on the products they sell. This app has nothing to sell, shows how every
figure is worked out, and puts a dollar figure on what adviser fees cost over a career.

> For education only. This is a student portfolio project, not financial advice, and
> the author is not a licensed financial adviser.

## How you use it

1. **Answer a few questions first.** Before any page opens, a short interview asks
   about you, your money and your life, and works your goals out from the answers.
   You are never asked to list goals cold, and you never have to visit several pages
   to fill things in. Afterwards everything you entered can be viewed and changed on
   the Profile, Spending and Goals pages, and your balances become your first
   check-in on the Tracker. See the framework below.
2. **Learn what it takes.** Your plan explains each goal: what you need to know, how
   much to put aside each month, where to keep the money given how soon you need it,
   and which schemes help. It also tells you whether you can afford all your goals at
   once, and which to fund first if not.
3. **See where your money goes.** The Spending page splits your monthly spending into
   needs and wants, checks it against the 50/30/20 rule, and lets you try spending
   less on each want to see what it frees up for your goals and your retirement.
4. **Track your progress.** The Tracker takes a monthly check-in of your balances and
   shows your net worth over time and how each goal is keeping pace.

The welcome screen also offers a sample client with six months of history, for
looking around without entering anything.

## The goal interview framework

Most people cannot name their financial goals when asked directly, which is why a
good adviser asks about their life instead. The interview starts with a fact-find of
where you stand, then follows the financial planning pyramid from the base up. Each
layer is only worth building once the one below it holds, so the order of the
questions is also the order in which goals should be funded.

| Layer | What it asks | What it produces |
|---|---|---|
| Where you stand | Age, citizenship, partner, home ownership; income, spending, savings, investments and CPF | Your profile. CPF balances can be estimated from age and salary if you don't know them. |
| 1. Safety net | Whether anyone relies on you; insurance you already have; whether you owe money. Your cash is compared with your spending. | Emergency fund, protection, clearing debt |
| 2. Next five years | Which life events you expect, when, and roughly what they cost | Wedding, home, children's education, a big purchase |
| 3. Later life | The age you want work to be optional, the lifestyle you want then, and five questions on how you handle investment risk | Retirement, and your risk profile |
| 4. Extras | Whether spare money should keep growing; anything else, in your own words | Growing wealth, anything not yet covered |

Three rules shape the questions:

- **Ask about life, not finance.** "Does anyone rely on your income?" in place of
  "how much life insurance do you need?". The app works out the finance.
- **Offer answers.** Every life question has a few choices or a slider with a
  starting value, so nobody faces a blank box. Money figures start blank, so nobody
  keeps an example figure by accident; only age, salary, spending and cash are
  required. The last question is free text, and it is optional.
- **Fixed rules, shown working.** Each answer maps to the profile or a goal by a rule in
  `fa/discovery.py`. The same answers always give the same plan, and every goal
  shows the answer it came from.

The interview ends with a review of what it heard, in funding order, where you can
drop any goal before it is added. You can run it again whenever life changes: it
starts from your saved figures, and updates your existing goals without losing the
progress you have tracked.

The optional free-text answer is read with keyword and pattern matching, not a
language model, so the app runs offline with no API key. Your data is saved to
`data/my_plan.json` on your own computer, which git ignores. If you deploy the app
publicly, set the environment variable `FA_NO_DISK=1` so nothing is written to the
server and each visitor's data stays in their own session.

## What it works out

| An adviser's job | What the app does |
|---|---|
| Goal setting | Nine kinds of goal: emergency fund, home, retirement, wedding, children's education, clearing debt, protection, a big purchase, and growing wealth. Each is costed in today's dollars. |
| Spending review | Fourteen categories, each a need or a want. Take-home pay is checked against the 50/30/20 rule (from *All Your Worth* by Elizabeth Warren and Amelia Warren Tyagi), high insurance and housing costs are flagged against the MoneySense and HDB benchmarks, and each want comes with a Singapore-specific tip. |
| Fact-find | Collected in the interview and shown on the Profile page: income, spending, savings, CPF, debts, cover and attitude to risk. |
| Review | Monthly check-ins, net worth history and a status for every goal. |
| Financial needs analysis | Emergency fund, death and disability cover, and critical illness cover against the MoneySense guidelines. Death cover is shown two ways: the 9x-income rule of thumb, and a figure built from your own debts and dependants. |
| CPF and retirement | This year's contributions, a year-by-year projection of all four accounts to 65, and an estimated CPF LIFE payout in today's dollars. |
| Investment planning | A five-question risk profile, a three-fund model portfolio, 2,000 Monte Carlo paths towards your retirement target, and the monthly amount that gives a 3-in-4 chance of reaching it. |
| Keeping you informed | Rules match you to schemes such as BTO flats, the Enhanced CPF Housing Grant, SRS and CPF top-ups, explain why in your own numbers, and pull the past month's headlines on each. |
| The annual review | An ordered to-do list on the Overview page. |

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Run the tests with `pytest`.

## How it is built

```
app.py            Loads saved state, builds the plan, sets up navigation
views/            One file per page; Streamlit and Plotly only
fa/
  constants.py    Every Singapore figure, with its source, in one place
  profile.py      The client fact-find as a dataclass
  cpf.py          Contributions, projection, CPF LIFE estimate
  tax.py          Resident income tax, used to value tax reliefs
  needs.py        Emergency fund and protection gaps
  invest.py       Risk profile, model portfolio, Monte Carlo
  schemes.py      Scheme rules matched against the profile
  news.py         Headlines from the Google News RSS feed
  plan.py         Combines the engines into a plan and a to-do list
  discovery.py    The goal interview: questions and the rules that map answers to goals
  spending.py     Spending categories, the 50/30/20 check, cut-back what-ifs
  goals.py        Reads goals from text, costs them, assesses progress
  store.py        Saved profile, goals and check-ins
tests/            Checks against published figures and hand-worked cases
```

The `fa` package has no Streamlit imports, so the calculations can be tested and
reused without the interface.

## Where the numbers come from

All figures were checked on 10 November 2026 and live in `fa/constants.py`.

- **CPF**: contribution and allocation rates from 1 January 2026, the $8,000 monthly
  wage ceiling, Q4 2026 interest rates, and the 2026 retirement and healthcare sums
  (CPF Board).
- **CPF LIFE**: calibrated to CPF Board's illustration that the 2026 Full Retirement
  Sum of $220,400 at 55 pays about $1,780 a month from 65. A test checks the
  projection reproduces this to within 5%.
- **Protection**: 9x income for death and disability, 4x for critical illness, and at
  most 15% of income on premiums (MAS and MoneySense Basic Financial Planning Guide).
- **Tax**: resident rates from Year of Assessment 2024 (IRAS).
- **Housing**: income ceilings and the Enhanced CPF Housing Grant table (HDB).

## Limits

- The 50/30/20 rule is a rule of thumb. High rent or supporting parents can push
  needs above 50% for good reasons, and the page says so.
- The free-text answer is keyword based. It handles plain statements well and will
  miss unusual phrasing; every goal can also be added from a list and edited.
- Default goal costs, such as a $450,000 flat or a $40,000 wedding, and the three
  retirement lifestyles ($1,800, $3,000 and $5,000 a month) are starting assumptions
  for you to replace.
- Money set aside for one goal is not checked against another, so the same cash can
  be counted towards both an emergency fund and a wedding.
- The CPF projection moves in yearly steps and holds 2026 rates constant, so it will
  differ slightly from CPF Board's own calculators.
- Scheme matching is a screen, not an eligibility ruling. It does not check every
  condition, such as HDB's rules on family nucleus or employment history.
- Investment returns are assumptions, modelled as lognormal with no fat tails.
- Only CPF LIFE counts as retirement income. Ordinary Account savings left at 65 are
  ignored, which makes the shortfall conservative.
- Self-employed people, permanent residents in their first two years, and pensions
  are not handled.

## What comes next

- An LLM layer that explains the plan in plain language and answers follow-up
  questions, with the calculators as its source of truth.
- Comparing specific products: term against whole life, and buy-term-invest-the-rest.
- Planning for a home purchase, including loan affordability and CPF usage.
