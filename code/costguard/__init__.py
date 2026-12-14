"""costguard: budget enforcement and usage accounting for every model call the solution makes."""
from pathlib import Path

from .ledger import BudgetError, Ledger, NotAuthorized, Policy, Reservation
from .prices import PriceTable

CODE_DIR = Path(__file__).resolve().parents[1]
CONFIG_DIR = CODE_DIR / "config"
DEFAULT_LEDGER = CODE_DIR / "runs" / "ledger.sqlite"


def open_ledger(path: Path | None = None, prices: Path | None = None, budget: Path | None = None) -> Ledger:
    return Ledger(path or DEFAULT_LEDGER, PriceTable.load(prices or CONFIG_DIR / "prices.toml"),
                  Policy.load(budget or CONFIG_DIR / "budget.toml"))


__all__ = ["BudgetError", "Ledger", "NotAuthorized", "Policy", "PriceTable", "Reservation", "open_ledger"]
