"""What the Claude writing step costs, per edition and per month.

Every API call is priced from its own ``usage`` block and appended to a CSV
ledger. A monthly budget (``PEARSON_PRESS_MONTHLY_BUDGET``, default $15) stops
new writing calls once it is spent; the paper then prints box-score briefs.

These are Pearson Press's own estimates from published list prices. The
Anthropic Console's usage page is the source of truth for the actual bill.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

# USD per million tokens: (input, output, cache read, cache write).
PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-opus-5": (5.00, 25.00, 0.50, 6.25),
    "claude-opus-4-8": (5.00, 25.00, 0.50, 6.25),
    "claude-sonnet-5-5": (2.00, 10.00, 0.20, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
DEFAULT_BUDGET = 50.00
FIELDS = ("timestamp", "edition_date", "model", "input_tokens", "output_tokens",
          "cache_read_tokens", "cache_write_tokens", "cost_usd")


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    flat: float = 0.0  # per-use charges (web searches)

    @property
    def cost(self) -> float:
        if self.flat:
            return self.flat
        # A fallback can be served by another model; unknown models price as the main one.
        rates = PRICES.get(self.model, PRICES["claude-opus-5-5"])
        return (self.input_tokens * rates[0] + self.output_tokens * rates[1]
                + self.cache_read_tokens * rates[2] + self.cache_write_tokens * rates[3]) / 1_000_000

    def summary(self) -> str:
        return f"{self.input_tokens / 1000:.1f}k in / {self.output_tokens / 1000:.1f}k out, ${self.cost:.2f}"


def usage_from_response(response: Any) -> Usage:
    usage = response.usage
    return Usage(
        model=str(getattr(response, "model", "") or ""),
        input_tokens=getattr(usage, "input_tokens", 0) or 0,
        output_tokens=getattr(usage, "output_tokens", 0) or 0,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
    )


class Ledger:
    def __init__(self, path: Path) -> None:
        self.path = path

    def record(self, edition_date: date, usage: Usage) -> None:
        new = not self.path.exists()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            if new:
                writer.writerow(FIELDS)
            writer.writerow((
                datetime.now().isoformat(timespec="seconds"), edition_date.isoformat(), usage.model,
                usage.input_tokens, usage.output_tokens, usage.cache_read_tokens,
                usage.cache_write_tokens, f"{usage.cost:.4f}",
            ))

    def _rows(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []
        with self.path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def month_to_date(self, today: date) -> float:
        """Spend for calls made this calendar month (by when they ran, not edition date)."""

        prefix = today.strftime("%Y-%m")
        return sum(float(row["cost_usd"]) for row in self._rows() if row["timestamp"].startswith(prefix))

    def edition_total(self, edition_date: date) -> float:
        return sum(float(row["cost_usd"]) for row in self._rows() if row["edition_date"] == edition_date.isoformat())


def monthly_budget() -> float:
    try:
        return float(os.environ.get("PEARSON_PRESS_MONTHLY_BUDGET", DEFAULT_BUDGET))
    except ValueError:
        return DEFAULT_BUDGET
