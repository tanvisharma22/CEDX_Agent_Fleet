"""LLM cost and step budget enforcement."""
from __future__ import annotations

from settings import MAX_COST_USD_PER_RECORD, MAX_STEPS_PER_RECORD


class BudgetTracker:
    def __init__(self, max_cost: float | None = None, max_steps: int | None = None):
        self.max_cost = max_cost if max_cost is not None else MAX_COST_USD_PER_RECORD
        self.max_steps = max_steps if max_steps is not None else MAX_STEPS_PER_RECORD
        self.cost = 0.0
        self.steps = 0

    def add_step(self, cost_usd: float = 0.0) -> bool:
        self.steps += 1
        self.cost += cost_usd
        return self.steps <= self.max_steps and self.cost <= self.max_cost

    def exceeded(self) -> bool:
        return self.steps > self.max_steps or self.cost > self.max_cost
