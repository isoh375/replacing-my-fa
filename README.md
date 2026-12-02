# Replacing My FA

[![Tests](https://github.com/isoh375/replacing-my-fa/actions/workflows/tests.yml/badge.svg)](https://github.com/isoh375/replacing-my-fa/actions/workflows/tests.yml)

A web app that does the core jobs of a Singapore financial adviser (FA). You start
with a conversation with an AI adviser, the way you would with a human one: it gets to
know you, works out with you what your goals should be, and sets up your plan once you
accept. The app then works out your goals and protection gaps, projects your CPF, plans
your investments, reviews your spending, and tells you which government schemes apply
to you. The chat stays available to explain the plan and to update it when life
changes. Each person signs up with an email and password and keeps their own plan.

It comes in two front ends over one Python engine:

- **A web app**: a FastAPI backend with a React frontend, for anyone to sign up and use.
- **A Streamlit app**: the same pages, quicker to run and change, for analysis and demos.

The name is a joke, but the point is serious. Most advisers in Singapore are paid by
commission on the products they sell. This app has nothing to sell, shows how every
figure is worked out, and puts a dollar figure on what adviser fees cost over a career.

> For education only. This is a student portfolio project, not financial advice, and
> the author is not a licensed financial adviser.

## Screenshots

![Your adviser: the reply to a pay rise, with a proposal card listing each change and its effect on the plan](docs/screenshots/adviser.png)

*Your adviser, replying to "my salary just went up to $5,500". The reply is a real
Claude response for the sample client. The card underneath is written by the app:
it lists each change and works out its effect with the same calculators every page
uses. Nothing is saved until Accept.*

| Home | Spending | Investing |
|---|---|---|
| ![Home: net worth, money left over, goal progress and status](docs/screenshots/home.png) | ![Spending: needs, wants and saving against the 50/30/20 guide](docs/screenshots/spending.png) | ![Investing: model portfolio and 2,000 simulated market paths against the retirement target](docs/screenshots/investing.png) |
| Goals in funding order, with what each needs a month | Take-home pay split into needs, wants and saving | A model portfolio, and the chance of reaching the retirement target |

## How you use it

1. **Talk it through first.** Before any page opens, you chat with the adviser about
   your situation, your money and what you want from life. It suggests goals that fit
   and proposes your plan as a card listing every figure; nothing is saved until you
   accept. If you'd rather fill in a form, or the AI is switched off, a short guided
   interview does the same job (see the framework below). Either way, everything can
   be viewed and changed afterwards on the Profile, Spending and Goals pages, and your
   balances become your first check-in on the Tracker.
2. **Learn what it takes.** Your plan explains each goal: what you need to know, how
   much to put aside each month, where to keep the money given how soon you need it,
   and which schemes help. It also tells you whether you can afford all your goals at
   once, and which to fund first if not.
3. **See where your money goes.** The Spending page splits your monthly spending into
   needs and wants, checks it against the 50/30/20 rule, and lets you try spending
   less on each want to see what it frees up for your goals and your retirement.
4. **Track your progress.** The Tracker takes a monthly check-in of your balances and
   shows your net worth over time and how each goal is keeping pace.
5. **Come back to the adviser.** The Your adviser page explains your plan in plain
   English, answers questions such as "why is my home goal behind?", and, when you
   tell it something has changed ("I got a pay rise"), proposes an update for you to
   accept or decline. The last accepted change can be undone. See below.

The welcome screen also offers a sample client with six months of history, for
looking around without entering anything.

## The AI adviser

An adviser's real value is the conversation: understanding your life, deciding with you
what matters most, and explaining what the numbers mean. Your adviser provides that
with Claude (Anthropic's model, `claude-opus-5-5` by default), but the calculators stay
in charge and you stay in control:

- **The model talks; the app calculates.** The model never works out a figure. It
  changes the plan only through one tool, `propose_changes`, which takes profile
  figures and goals to add, change or remove. `fa/advisor.py` checks each proposal
  with the same rules as the app's forms (`fa/edits.py`), costs it with the same
  engines every page uses, and sends the results back to the model so it can explain
  them.
- **Nothing is saved until you accept.** Each proposal appears as a card listing
  exactly what will change, written by the app rather than the model, and what it
  does to your plan: take-home pay, money left over, what your goals need, your
  chance of reaching your retirement target. Accepting checks it again against your
  plan as it is now. The last accepted change can be undone, unless you have changed
  the plan since.
- **It answers from your figures.** Once your plan is set up, each message is sent
  with a fact sheet built by `fa/explain.py`: your profile, spending and 50/30/20
  check, goals and their status, protection gaps, CPF projection, retirement
  simulation, matched schemes and the to-do list. The model is told not to invent
  figures or rules, to say when something isn't covered and point to the page that
  is, and not to name products, funds or insurers.
- **Privacy.** The fact sheet and the conversation are sent to Anthropic's API; email
  addresses and account ids are not. The conversation is saved with your plan, so it
  is encrypted with it when `FA_ENCRYPTION_KEY` is set, and deleted with it.
- **Cost control.** Each person can send 40 messages a day (`FA_AI_DAILY_LIMIT`), each
  capped at 4,000 characters, and each reply reuses a cached copy of the instructions.
- **Off by default.** Without `ANTHROPIC_API_KEY` the app sets up plans with the
  guided interview, the chat says it is switched off, and everything else works as
  before. The tests replace the model with a scripted stand-in, so they run offline
  and cost nothing.

## The goal interview framework

This is the guided form, used when the AI adviser is switched off or for anyone who
prefers a form, and the same layered approach the adviser is told to follow.

Most people cannot name their financial goals when asked directly, which is why a
good adviser asks about their life instead. The interview starts with a fact-find of
where you stand, then follows the financial planning pyramid from the base up. Each
layer is only worth building once the one below it holds, so the order of the
questions is also the order in which goals should be funded.

| Layer | What it asks | What it produces |
|---|---|---|
| Where you stand | Age, citizenship, partner, home ownership and stage of life; income, spending, savings, investments and CPF | Your profile. Salary can be given before CPF or as take-home pay, and CPF balances can be estimated from age and salary if you don't know them. |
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

**Stage of life.** The first step asks which of five stages you are in: starting out,
settling down, raising a family, established, or nearing retirement. The stage changes
no figure. It decides what the app tells you to focus on (shown on the review and the
Goals page), which life events it suggests you might be planning, one task on the to-do
list (such as "Prepare for 55 and 65"), and, for the established stage, a goal to keep
spare money invested. Profiles saved before the question existed get a first guess from
age, which you can change on the Profile page.

**Take-home pay.** If you know what reaches your bank rather than your payslip figure,
give that instead. The app works out the salary before CPF from your age's employee
contribution rate and the $8,000 wage ceiling, stores that, and shows your salary the way
you gave it next time.

The interview ends with a review of what it heard, in funding order, where you can
drop any goal before it is added. You can run it again whenever life changes: it
starts from your saved figures, and updates your existing goals without losing the
progress you have tracked.

The optional free-text answer is read with keyword and pattern matching, not a
language model, so the app runs offline with no API key.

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
| The annual review | An ordered to-do list on the Home page. |
| The conversation | Your adviser: Claude, an AI model, sets up and updates the plan with you through proposals you accept, and explains it using only the figures the app has worked out. |

## Run it on your own computer

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` (and `.streamlit/secrets.toml.example` to
`.streamlit/secrets.toml` for the Streamlit app), and add your `ANTHROPIC_API_KEY` to
turn on the AI adviser. Then start either front end. Both save to `data/app.db`
(SQLite, ignored by git) and share it, so a plan made in one opens in the other.

```bash
uvicorn api.main:app --reload --env-file .env   # web app at http://localhost:8000, API docs at /docs
streamlit run app.py                            # Streamlit app at http://localhost:8501
```

Without `FA_ACCOUNTS=1` there is a single local user and no sign-in screen. Run the
tests with `pytest`.

On Windows with Smart App Control, the `streamlit.exe` and `uvicorn.exe` launchers can be
blocked. Start them through Python instead: `python -m streamlit run app.py`,
`python -m uvicorn api.main:app --reload --env-file .env` and `python -m pytest`.

## Accounts, storage and privacy

| Setting | What it does |
|---|---|
| `FA_ACCOUNTS=1` | Turns on email and password accounts. Without it there is one local user, which suits your own computer. |
| `DATABASE_URL` | A shared Postgres database (Supabase, Neon or any other). Without it, plans and accounts go to `data/app.db`. |
| `FA_ENCRYPTION_KEY` | Encrypts each plan before it is written, so the database never holds anyone's finances in plain text. |
| `ANTHROPIC_API_KEY` | Turns on the AI adviser. `FA_AI_MODEL` and `FA_AI_DAILY_LIMIT` change the model and the daily allowance. |
| `FA_NO_DISK=1` | Keeps plans in memory only, for demos. |

The web app reads these from the environment (or `.env`, with `--env-file .env`); the
Streamlit app also reads them from `.streamlit/secrets.toml`. Templates are in
`.env.example` and `.streamlit/secrets.toml.example`. Both apps share one set of
accounts, so the same email and password open the same plan in either.

How accounts are kept safe (`fa/accounts.py`):

- Passwords are never stored: each is hashed with scrypt and a random salt, and
  checked in constant time.
- Signing in returns a random session token that lasts 30 days. The database keeps
  only its SHA-256 hash, and signing out deletes it.
- After five wrong passwords, an email is locked for 15 minutes, and an unknown email
  takes as long to refuse as a wrong password, so the app doesn't reveal who has an
  account.
- There is no password reset yet, because that needs an email service.

Singapore's Personal Data Protection Act asks that personal data is kept only as long
as needed and can be withdrawn, so every user can download their plan as JSON, or
delete their account and everything in it, from the Profile page.

## Put it online

1. **Database.** Create a free Supabase project and copy its connection string
   (Project settings, Database, the "Transaction pooler" URI). Generate an encryption
   key with
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
2. **AI key (optional).** Create an API key in the Claude Console
   (https://platform.claude.com) and set a monthly spend limit there.
3. **Web app on Render.** Create a Blueprint from this repository; `render.yaml`
   sets it up with accounts switched on. Enter `DATABASE_URL`, `FA_ENCRYPTION_KEY` and
   `ANTHROPIC_API_KEY` when asked.
4. **Streamlit app on Streamlit Community Cloud (optional).** Deploy `app.py` from this
   repository, and paste `.streamlit/secrets.toml.example`, filled in, as the app's
   secrets. Use the same database and key as the web app so they share accounts.

## How it is built

```
api/
  main.py         FastAPI routes: chat, interview, profile, goals, spending, tracker, analysis
  service.py      Turns a saved plan into the JSON each screen needs
  auth.py         Works out who is calling from their session token
web/              The browser app: React and Plotly as ES modules, no build step
  js/app.js       Sign-in form, the welcome gate, navigation
  js/pages/       One file per page
app.py            Streamlit: signs in, loads the user's plan, sets up navigation
views/            Streamlit pages; Streamlit and Plotly only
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
  store.py        Plans, accounts and sessions in SQLite or Postgres, plans optionally encrypted
  accounts.py     Sign-up, sign-in and sessions: password hashing, expiry, lockout
  advisor.py      The AI adviser: instructions, the propose_changes tool, accept and undo
  edits.py        The rules for changing a profile or a goal, shared by the forms and the chat
  explain.py      The fact sheet the AI adviser is given, and its on switch and daily limit
tests/            Checks against published figures, hand-worked cases, the API and storage
```

The `fa` package knows nothing about Streamlit or the web, so both front ends share
every calculation, and the tests check it directly. The browser app loads React from
a CDN as ES modules instead of using a bundler, so there is no JavaScript build step
and the whole project runs from one `pip install`.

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
- The adviser's replies come from a language model. It is told to use only the app's
  figures, and every change it suggests is checked and shown to you before it is
  saved, but its explanations can still be wrong or incomplete, and the page says so.
- In the Streamlit app, refreshing the page signs you out, because Streamlit keeps no
  cookie for its own sign-in. The web app keeps you signed in for 30 days.

## What comes next

- Password reset by email, and signing in with Google as an option.
- Comparing specific products: term against whole life, and buy-term-invest-the-rest.
- Planning for a home purchase, including loan affordability and CPF usage.
