"""The fact-find: everything the app knows about a client."""

from dataclasses import dataclass, field


@dataclass
class ClientProfile:
    # About you
    age: int = 27
    citizen: bool = True
    married: bool = False
    dependants: int = 0
    years_of_support: int = 0        # how long dependants would need support
    owns_property: bool = False
    first_timer: bool = True
    life_stage: str = ""             # a key of fa.discovery.STAGES; "" if never asked

    # Cash flow (monthly, gross)
    monthly_income: float = 4_500    # always before CPF; see salary_basis
    salary_basis: str = "gross"      # how the user prefers to enter it: "gross" or "net"
    partner_income: float = 0
    annual_bonus: float = 4_500
    monthly_expenses: float = 2_200
    spending: dict = field(default_factory=dict)   # category -> monthly amount; see fa/spending.py

    # What you have
    cash_savings: float = 18_000
    investments: float = 6_000
    cpf_oa: float = 22_000
    cpf_sa: float = 7_000
    cpf_ma: float = 9_000
    debts: float = 0                 # outstanding loans incl. mortgage
    oa_housing_monthly: float = 0    # OA used for the mortgage each month

    # Existing cover
    cover_death: float = 0
    cover_ci: float = 0
    has_shield_plan: bool = False

    # Goals
    retire_age: int = 63
    retirement_income: float = 3_000  # monthly, in today's dollars
    monthly_investment: float = 600
    risk_answers: list = field(default_factory=lambda: [3, 3, 2, 3, 3])

    @property
    def annual_income(self) -> float:
        return self.monthly_income * 12 + self.annual_bonus

    @property
    def household_income(self) -> float:
        return self.monthly_income + (self.partner_income if self.married else 0)

    @property
    def liquid_assets(self) -> float:
        return self.cash_savings + self.investments

    @property
    def cpf_total(self) -> float:
        return self.cpf_oa + self.cpf_sa + self.cpf_ma
