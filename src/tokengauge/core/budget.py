"""
Budget manager — set limits, track spending, and receive alerts
before you blow past your monthly AI token budget.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from .tracker import TokenTracker


@dataclass
class BudgetConfig:
    """Monthly budget configuration."""
    monthly_limit_usd: float
    alert_thresholds: list[float] = field(default_factory=lambda: [0.50, 0.75, 0.90, 1.0])
    daily_limit_usd: Optional[float] = None
    reset_day: int = 1  # Day of month to reset


@dataclass
class BudgetAlert:
    """An alert triggered by budget thresholds."""
    level: str  # info, warning, critical
    threshold_pct: float
    current_spend: float
    remaining: float
    projected_month_end: float
    message: str


class BudgetManager:
    """Manage AI token budgets with threshold alerts."""

    def __init__(self, tracker: TokenTracker, config: BudgetConfig):
        self.tracker = tracker
        self.config = config
        self.alerts: list[BudgetAlert] = []
        self._last_reset = datetime.now()

    @property
    def current_monthly_spend(self) -> float:
        """Total spending for current month (based on session dates)."""
        now = datetime.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0)
        total = 0.0
        for session in self.tracker.sessions.values():
            if session.started_at >= month_start:
                total += session.cost_estimate
        return total

    @property
    def daily_spend(self) -> float:
        """Total spending for today."""
        today = datetime.now().strftime("%Y-%m-%d")
        summaries = self.tracker.get_daily_summaries(days=30)
        for s in summaries:
            if s.date == today:
                return s.estimated_cost
        return 0.0

    def project_month_end(self) -> float:
        """Project end-of-month spending based on current daily burn rate."""
        now = datetime.now()
        days_in_month = 30  # approximation
        days_elapsed = now.day
        days_remaining = days_in_month - days_elapsed

        if days_elapsed == 0:
            return self.current_monthly_spend

        daily_rate = self.current_monthly_spend / days_elapsed
        projected = self.current_monthly_spend + (daily_rate * days_remaining)
        return round(projected, 2)

    def check_budget(self) -> list[BudgetAlert]:
        """Check all budget thresholds and generate alerts."""
        alerts = []
        spend = self.current_monthly_spend
        limit = self.config.monthly_limit_usd
        projected = self.project_month_end()

        for threshold in self.config.alert_thresholds:
            limit_at_threshold = limit * threshold
            if spend >= limit_at_threshold:
                # Avoid duplicate alerts for same threshold
                pct = int(threshold * 100)
                remaining = limit - spend

                if threshold >= 1.0:
                    level, msg = "critical", (
                        f"BUDGET EXCEEDED: ${spend:.2f} spent of ${limit:.2f} limit. "
                        f"Projected month-end: ${projected:.2f}"
                    )
                elif threshold >= 0.90:
                    level, msg = "critical", (
                        f"CRITICAL: {pct}% of budget used (${spend:.2f}/${limit:.2f}). "
                        f"Only ${remaining:.2f} remaining. Projected: ${projected:.2f}"
                    )
                elif threshold >= 0.75:
                    level, msg = "warning", (
                        f"WARNING: {pct}% of budget used. ${remaining:.2f} left. "
                        f"Projected month-end: ${projected:.2f}"
                    )
                else:
                    level, msg = "info", (
                        f"INFO: {pct}% of monthly budget reached. "
                        f"On track for ${projected:.2f} by month-end."
                    )

                alerts.append(BudgetAlert(
                    level=level,
                    threshold_pct=threshold,
                    current_spend=round(spend, 2),
                    remaining=round(remaining, 2),
                    projected_month_end=projected,
                    message=msg,
                ))

        # Daily limit check
        if self.config.daily_limit_usd and self.daily_spend > self.config.daily_limit_usd:
            alerts.append(BudgetAlert(
                level="warning",
                threshold_pct=1.0,
                current_spend=round(self.daily_spend, 2),
                remaining=round(self.config.daily_limit_usd - self.daily_spend, 2),
                projected_month_end=projected,
                message=f"Daily limit exceeded: ${self.daily_spend:.2f} > "
                        f"${self.config.daily_limit_usd:.2f}",
            ))

        self.alerts = alerts
        return alerts

    def get_status(self) -> dict:
        """Get comprehensive budget status."""
        self.check_budget()
        return {
            "monthly_limit": self.config.monthly_limit_usd,
            "current_spend": round(self.current_monthly_spend, 2),
            "daily_spend": round(self.daily_spend, 2),
            "remaining": round(self.config.monthly_limit_usd - self.current_monthly_spend, 2),
            "projected_month_end": self.project_month_end(),
            "utilization_pct": round(
                self.current_monthly_spend / self.config.monthly_limit_usd * 100, 1
            ),
            "alerts": [a.__dict__ for a in self.alerts],
        }
