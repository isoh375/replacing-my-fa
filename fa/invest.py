"""Risk profiling, a model portfolio, and Monte Carlo goal projections.

Everything here works in today's dollars: returns are converted to real
returns, and contributions are assumed to rise with inflation.
"""

from dataclasses import dataclass

import numpy as np

from . import constants as c

RISK_QUESTIONS = [
    ("Your portfolio falls 20% in a month. What do you do?",
     ["Sell everything", "Sell some", "Hold and wait", "Buy more"]),
    ("How stable is your income?",
     ["Irregular", "Somewhat variable", "Stable", "Very stable, several sources"]),
    ("How much investing experience do you have?",
     ["None", "Savings plans only", "Funds or ETFs", "Individual stocks for years"]),
    ("Which matters more to you?",
     ["Not losing money", "Mostly safety", "Mostly growth", "Maximum growth"]),
    ("If this money halved, how would your life change?",
     ["Severely", "Noticeably", "A little", "Not at all"]),
]

# (minimum score, label, equity share)
RISK_BANDS = [(18, "Aggressive", 0.90), (14, "Growth", 0.70),
              (10, "Balanced", 0.50), (0, "Conservative", 0.20)]


def risk_profile(answers: list[int]) -> tuple[str, float]:
    """Answers are 1-4 per question. Returns (label, equity share)."""
    score = sum(answers)
    for minimum, label, equity in RISK_BANDS:
        if score >= minimum:
            return label, equity
    return RISK_BANDS[-1][1:]


def horizon_cap(years: float) -> float:
    """Most equity the time horizon can bear, whatever the risk appetite."""
    if years < 3:
        return 0.20
    if years < 5:
        return 0.40
    if years < 10:
        return 0.60
    return 1.00


@dataclass
class Portfolio:
    weights: dict          # asset class -> weight
    expected_return: float  # nominal, before fees
    volatility: float


def model_portfolio(equity_share: float) -> Portfolio:
    cash = 0.10 if equity_share <= 0.5 else 0.05
    cash = min(cash, 1 - equity_share)
    bonds = 1 - equity_share - cash
    weights = {"Global equities": equity_share, "Singapore bonds": bonds, "Cash / SSB": cash}

    (re, ve), (rb, vb), (rc, vc) = (c.ASSET_CLASSES[k] for k in weights)
    expected = equity_share * re + bonds * rb + cash * rc
    variance = ((equity_share * ve) ** 2 + (bonds * vb) ** 2 + (cash * vc) ** 2
                + 2 * equity_share * bonds * ve * vb * c.EQUITY_BOND_CORRELATION)
    return Portfolio(weights, expected, float(np.sqrt(variance)))


def real_return(nominal: float, fee: float = 0.0, inflation: float = c.INFLATION) -> float:
    return (1 + nominal - fee) / (1 + inflation) - 1


def simulate(
    initial: float,
    monthly_contribution: float,
    years: int,
    portfolio: Portfolio,
    *,
    fee: float = c.LOW_COST_FEE,
    n_paths: int = 2_000,
    seed: int = 7,
) -> np.ndarray:
    """Portfolio value in today's dollars. Shape: (n_paths, years + 1)."""
    months = years * 12
    mu = np.log1p(real_return(portfolio.expected_return, fee))
    sigma = portfolio.volatility
    rng = np.random.default_rng(seed)
    log_returns = rng.normal((mu - sigma**2 / 2) / 12, sigma / np.sqrt(12), (n_paths, months))
    growth = np.exp(log_returns)

    values = np.empty((n_paths, years + 1))
    balance = np.full(n_paths, float(initial))
    values[:, 0] = balance
    for m in range(months):
        balance = (balance + monthly_contribution) * growth[:, m]
        if (m + 1) % 12 == 0:
            values[:, (m + 1) // 12] = balance
    return values


def retirement_target(
    monthly_income_wanted: float,
    cpf_life_monthly: float,
    retire_age: int,
    *,
    planning_age: int = c.PLANNING_AGE,
    real_rate: float = c.POST_RETIREMENT_REAL_RETURN,
) -> float:
    """Savings needed at retirement, in today's dollars.

    CPF LIFE only starts at 65, so earlier years are funded entirely from
    savings. CPF LIFE payouts are level in dollar terms, so their buying
    power is eroded by inflation over the retirement.
    """
    total = 0.0
    for i, age in enumerate(range(retire_age, planning_age)):
        cpf = 0.0
        if age >= c.CPF_LIFE_START_AGE:
            cpf = cpf_life_monthly / (1 + c.INFLATION) ** (age - c.CPF_LIFE_START_AGE)
        shortfall = max(0.0, monthly_income_wanted - cpf) * 12
        total += shortfall / (1 + real_rate) ** i
    return total


CONFIDENCE = 0.75   # "on track" means reaching the target in 3 of 4 simulations


def required_monthly_saving(target: float, initial: float, years: int, portfolio: Portfolio,
                            *, confidence: float = CONFIDENCE, fee: float = c.LOW_COST_FEE) -> float:
    """Monthly saving (today's dollars) that reaches `target` in `confidence` of paths.

    A path's final value is linear in the two inputs:
        final = initial x (growth of $1 invested now) + saving x (growth of $1 a month)
    so two simulations on the same random paths are enough to search over savings.
    """
    lump = simulate(1.0, 0.0, years, portfolio, fee=fee)[:, -1]
    stream = simulate(0.0, 1.0, years, portfolio, fee=fee)[:, -1]

    def success(saving):
        return (initial * lump + saving * stream >= target).mean()

    if success(0.0) >= confidence:
        return 0.0
    low, high = 0.0, max(1.0, target / (years * 12))
    while success(high) < confidence:
        high *= 2
    for _ in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if success(mid) < confidence else (low, mid)
    return high


def fee_drag(initial: float, monthly_contribution: float, years: int,
             nominal_return: float, low_fee: float = c.LOW_COST_FEE,
             high_fee: float = c.TYPICAL_ADVISED_FEE) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic growth under two fee levels, in today's dollars."""
    def path(fee):
        monthly = (1 + real_return(nominal_return, fee)) ** (1 / 12) - 1
        out, balance = [initial], float(initial)
        for m in range(years * 12):
            balance = (balance + monthly_contribution) * (1 + monthly)
            if (m + 1) % 12 == 0:
                out.append(balance)
        return np.array(out)
    return path(low_fee), path(high_fee)
