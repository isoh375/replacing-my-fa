"""Singapore figures used across the app.

Every number a calculation depends on lives here, with the source it came from,
so that updating the app for a new year means editing one file.

Figures were checked on 10 November 2026.
"""

AS_OF = "10 November 2026"

# --------------------------------------------------------------------------
# CPF contributions (private sector, citizens / PRs from 3rd year, wage > $750)
# Source: CPF Board, "CPF contribution changes from 1 January 2026"
# --------------------------------------------------------------------------
OW_CEILING_MONTHLY = 8_000          # Ordinary Wage ceiling from 1 Jan 2026
ANNUAL_WAGE_CEILING = 102_000       # Ordinary + Additional Wages subject to CPF

# (upper age inclusive, employer rate, employee rate)
CONTRIBUTION_RATES = [
    (55, 0.17, 0.20),
    (60, 0.16, 0.18),
    (65, 0.125, 0.125),
    (70, 0.09, 0.075),
    (200, 0.075, 0.05),
]

# Allocation as a share of wages: (upper age inclusive, OA, SA or RA, MA).
# The second figure goes to the Special Account up to 55 and to the
# Retirement Account after that.
# Source: CPF Board, "CPF allocation rates from 1 January 2026"
ALLOCATION_RATES = [
    (35, 0.23, 0.06, 0.08),
    (45, 0.21, 0.07, 0.09),
    (50, 0.19, 0.08, 0.10),
    (55, 0.15, 0.115, 0.105),
    (60, 0.12, 0.115, 0.105),
    (65, 0.035, 0.11, 0.105),
    (70, 0.01, 0.05, 0.105),
    (200, 0.01, 0.01, 0.105),
]

# --------------------------------------------------------------------------
# CPF interest. Source: CPF Board release, 22 September 2026 (Q4 2026 rates;
# 4% floor on SA/MA/RA extended to 31 December 2027)
# --------------------------------------------------------------------------
OA_RATE = 0.025
SMRA_RATE = 0.04
EXTRA_INTEREST_RATE = 0.01
EXTRA_INTEREST_CAP = 60_000         # first $60k of combined balances
EXTRA_INTEREST_OA_CAP = 20_000      # of which at most $20k from the OA
EXTRA_INTEREST_55_CAP = 30_000      # further 1% on the first $30k from age 55

# --------------------------------------------------------------------------
# Retirement and healthcare sums for 2026. Source: CPF Board
# --------------------------------------------------------------------------
BRS_2026 = 110_200
FRS_2026 = 220_400
ERS_2026 = 440_800
BHS_2026 = 79_000
SUMS_GROWTH = 0.035                 # announced yearly increase in BRS, kept as the assumption beyond 2027

CPF_LIFE_START_AGE = 65
# CPF Board's illustration: the 2026 FRS grows to about $330,100 by 65 and pays
# about $1,780 a month on the Standard Plan, i.e. 6.47% of the balance a year.
CPF_LIFE_PAYOUT_RATE = 1_780 * 12 / 330_100

# --------------------------------------------------------------------------
# Protection benchmarks. Source: MAS / MoneySense Basic Financial Planning Guide
# --------------------------------------------------------------------------
EMERGENCY_FUND_MONTHS = (3, 6)
DEATH_TPD_INCOME_MULTIPLE = 9
CI_INCOME_MULTIPLE = 4
INSURANCE_BUDGET_SHARE = 0.15       # at most 15% of income on protection
INVEST_SHARE_OF_TAKE_HOME = 0.10    # invest at least 10% of take-home pay

# --------------------------------------------------------------------------
# Resident income tax, Year of Assessment 2024 onwards. Source: IRAS
# (band width, marginal rate)
# --------------------------------------------------------------------------
TAX_BANDS = [
    (20_000, 0.0),
    (10_000, 0.02),
    (10_000, 0.035),
    (40_000, 0.07),
    (40_000, 0.115),
    (40_000, 0.15),
    (40_000, 0.18),
    (40_000, 0.19),
    (40_000, 0.195),
    (40_000, 0.20),
    (180_000, 0.22),
    (500_000, 0.23),
    (float("inf"), 0.24),
]
EARNED_INCOME_RELIEF = 1_000        # below age 55
SRS_CAP = 15_300                    # citizens and PRs
CPF_TOPUP_RELIEF_SELF = 8_000       # Retirement Sum Topping-Up, own account
PERSONAL_RELIEF_CAP = 80_000

# --------------------------------------------------------------------------
# Housing. Sources: HDB press releases (Feb 2026 launch; income ceilings
# revised 24 August 2026) and HDB's Enhanced CPF Housing Grant table
# --------------------------------------------------------------------------
BTO_INCOME_CEILING_FAMILY = 16_000
BTO_INCOME_CEILING_SINGLE = 8_000
BTO_SINGLE_MIN_AGE = 35
BTO_MIN_AGE = 21

# Enhanced CPF Housing Grant for families:
# (average monthly household income up to, grant). Singles get half the
# grant at half the income.
EHG_FAMILY_TABLE = [
    (1_500, 120_000), (2_000, 110_000), (2_500, 105_000), (3_000, 95_000),
    (3_500, 90_000), (4_000, 80_000), (4_500, 70_000), (5_000, 65_000),
    (5_500, 55_000), (6_000, 50_000), (6_500, 40_000), (7_000, 30_000),
    (7_500, 25_000), (8_000, 20_000), (8_500, 10_000), (9_000, 5_000),
]

HDB_LOAN_RATE = 0.026               # CPF OA rate + 0.1%
HDB_LOAN_TO_VALUE = 0.75            # so 25% is paid upfront, in CPF OA or cash
HDB_LOAN_YEARS = 25
MORTGAGE_SERVICING_RATIO = 0.30     # instalment cap as a share of gross income

# Starting points for goals. These are assumptions the user is expected to edit.
DEFAULT_FLAT_PRICE = 450_000
DEFAULT_RENOVATION = 40_000
DEFAULT_WEDDING = 40_000
DEFAULT_EDUCATION = 50_000          # a local degree, in today's dollars
DEFAULT_PURCHASE = 15_000
DEFAULT_WEALTH = 100_000
CREDIT_CARD_RATE = 0.26             # typical effective yearly rate on card debt
CASH_RATE = 0.02                    # savings accounts, SSBs, T-bills

# --------------------------------------------------------------------------
# Investment assumptions. These are planning assumptions, not forecasts, and
# are stated in nominal terms: (expected yearly return, yearly volatility)
# --------------------------------------------------------------------------
ASSET_CLASSES = {
    "Global equities": (0.065, 0.16),
    "Singapore bonds": (0.030, 0.05),
    "Cash / SSB": (0.020, 0.005),
}
EQUITY_BOND_CORRELATION = 0.2
INFLATION = 0.02
POST_RETIREMENT_REAL_RETURN = 0.015
PLANNING_AGE = 90                   # plan for money to last until this age
LOW_COST_FEE = 0.003                # broad index ETF / low-cost robo
TYPICAL_ADVISED_FEE = 0.018         # typical all-in cost of an advised fund or ILP
