"""
Anomaly detection engine — MiMo V2.5-Pro powered analysis
of token usage patterns to detect spikes, waste, and optimization opportunities.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from .tracker import DailySummary, TokenTracker


@dataclass
class Anomaly:
    """A detected anomaly in token usage."""
    severity: str  # low, medium, high, critical
    category: str  # spike, waste, pattern_change, over_budget
    description: str
    date: str
    tokens_affected: int
    estimated_waste: float  # USD
    suggestion: str


@dataclass
class OptimizationTip:
    """Actionable tip to reduce token spending."""
    category: str
    impact: str  # high, medium, low
    potential_savings_pct: float
    description: str
    implementation: str


class AnomalyDetector:
    """MiMo-powered anomaly detection for token usage patterns."""

    # Thresholds for rule-based pre-filtering
    SPIKE_THRESHOLD = 2.0       # 2x normal usage = spike
    WASTE_RATIO_THRESHOLD = 0.3  # 30% tool output to conversation ratio = waste
    BUDGET_ALERT_PCT = 0.85     # Alert at 85% of budget

    def __init__(self, tracker: TokenTracker, mimo_api_key: Optional[str] = None):
        self.tracker = tracker
        self.mimo_api_key = mimo_api_key
        self.detected: list[Anomaly] = []
        self.tips: list[OptimizationTip] = []

    def detect_spikes(self, days: int = 7) -> list[Anomaly]:
        """Detect usage spikes using rolling average comparison."""
        summaries = self.tracker.get_daily_summaries(days)
        if len(summaries) < 3:
            return []

        anomalies = []
        avg_tokens = sum(s.total_tokens for s in summaries) / len(summaries)

        for s in summaries:
            if avg_tokens > 0 and s.total_tokens > avg_tokens * self.SPIKE_THRESHOLD:
                overage = s.total_tokens - int(avg_tokens)
                waste = overage * 4.0 / 1_000_000  # rough $4/1M token cost
                anomalies.append(Anomaly(
                    severity="high" if overage > avg_tokens * 3 else "medium",
                    category="spike",
                    description=f"Token usage spiked to {s.total_tokens:,} — "
                                f"{overage/avg_tokens:.0f}x above {int(avg_tokens):,} average",
                    date=s.date,
                    tokens_affected=overage,
                    estimated_waste=round(waste, 3),
                    suggestion="Review sessions from this day for unnecessary tool calls "
                               "or verbose outputs. Consider context compression.",
                ))

        return anomalies

    def detect_waste(self, days: int = 7) -> list[Anomaly]:
        """Detect token waste from high tool-output-to-conversation ratios."""
        summaries = self.tracker.get_daily_summaries(days)
        anomalies = []

        for s in summaries:
            # Tool outputs are part of input tokens in coding agents
            # High input with low message count suggests tool output bloat
            if s.sessions > 0:
                tokens_per_session = s.total_input / s.sessions
                if tokens_per_session > 50_000:  # Suspiciously high input per session
                    waste_ratio = min(0.5, 1.0 - (50_000 / tokens_per_session))
                    waste_tokens = int(s.total_input * waste_ratio)
                    anomalies.append(Anomaly(
                        severity="medium",
                        category="waste",
                        description=f"High input volume: {tokens_per_session:,.0f} "
                                    f"tokens/session on {s.date} — possible tool output bloat",
                        date=s.date,
                        tokens_affected=waste_tokens,
                        estimated_waste=round(waste_tokens * 4.0 / 1_000_000, 3),
                        suggestion="Enable context compression to filter redundant tool outputs. "
                                   "Summarize large outputs before passing to model.",
                    ))

        return anomalies

    def check_budget(self, budget_limit: float) -> Optional[Anomaly]:
        """Check if current spending is approaching budget limit."""
        total_cost = self.tracker.get_total_cost()
        if total_cost >= budget_limit * self.BUDGET_ALERT_PCT:
            pct = total_cost / budget_limit * 100
            return Anomaly(
                severity="critical" if total_cost >= budget_limit else "high",
                category="over_budget",
                description=f"Token spending at ${total_cost:.2f} — "
                            f"{pct:.0f}% of ${budget_limit:.2f} budget",
                date=datetime.now().strftime("%Y-%m-%d"),
                tokens_affected=0,
                estimated_waste=0,
                suggestion="Reduce usage or increase budget. "
                           "Consider switching to cheaper models for non-critical tasks.",
            )
        return None

    def analyze(self, budget_limit: Optional[float] = None) -> dict:
        """Run full anomaly analysis. Returns structured results for MiMo integration."""
        results = {
            "spikes": [a.__dict__ for a in self.detect_spikes()],
            "waste": [a.__dict__ for a in self.detect_waste()],
            "budget": None,
            "summary": {},
        }

        if budget_limit:
            budget_anomaly = self.check_budget(budget_limit)
            if budget_anomaly:
                results["budget"] = budget_anomaly.__dict__

        # Aggregate summary
        all_anomalies = len(results["spikes"]) + len(results["waste"])
        total_waste = sum(
            a["estimated_waste"]
            for group in [results["spikes"], results["waste"]]
            for a in group
        )

        results["summary"] = {
            "total_anomalies": all_anomalies,
            "total_estimated_waste_usd": round(total_waste, 3),
            "severity": "critical" if total_waste > 10 else
                       "high" if total_waste > 5 else
                       "medium" if all_anomalies > 0 else "low",
            "recommendation": "Investigate anomalies and apply suggested fixes."
                              if all_anomalies > 0 else "Usage patterns look normal.",
        }

        return results

    def get_optimization_tips(self) -> list[OptimizationTip]:
        """Generate actionable optimization tips based on usage patterns."""
        tips = [
            OptimizationTip(
                category="context",
                impact="high",
                potential_savings_pct=35.0,
                description="Compress long conversation contexts to reduce input tokens",
                implementation="Use context compression tools that summarize old messages "
                               "while preserving code, errors, and decisions.",
            ),
            OptimizationTip(
                category="tool_output",
                impact="high",
                potential_savings_pct=25.0,
                description="Summarize large tool outputs before model consumption",
                implementation="Add a post-processing step that extracts only relevant "
                               "portions from tool outputs exceeding 5000 tokens.",
            ),
            OptimizationTip(
                category="model_selection",
                impact="medium",
                potential_savings_pct=15.0,
                description="Use cheaper models for boilerplate and formatting tasks",
                implementation="Route code formatting, simple refactors, and documentation "
                               "generation to smaller models. Reserve large models for reasoning.",
            ),
            OptimizationTip(
                category="session_hygiene",
                impact="medium",
                potential_savings_pct=10.0,
                description="Start fresh sessions instead of continuing very long ones",
                implementation="Reset conversations after 80-100 messages. Save critical "
                               "context to a file and reference it in the new session.",
            ),
            OptimizationTip(
                category="batch_processing",
                impact="low",
                potential_savings_pct=5.0,
                description="Batch similar queries instead of one-off requests",
                implementation="Group related code review or refactoring tasks into "
                               "a single session rather than spreading across multiple.",
            ),
        ]
        return tips

    def explain_to_mimo(self) -> str:
        """Generate a prompt for MiMo V2.5-Pro to analyze patterns deeper."""
        summaries = self.tracker.get_daily_summaries(7)
        breakdown = self.tracker.get_agent_breakdown()

        prompt = f"""Analyze these token usage patterns and suggest optimizations:

## 7-Day Usage
{json.dumps([{
    'date': s.date,
    'sessions': s.sessions,
    'total_tokens': s.total_tokens,
    'cost': round(s.estimated_cost, 3),
    'agents': list(s.agents_used)
} for s in summaries], indent=2)}

## Agent Breakdown
{json.dumps(breakdown, indent=2)}

## Total Cost
${self.tracker.get_total_cost():.3f}

Identify patterns, anomalies, and 3-5 concrete optimization recommendations.
Focus on actionable changes that would reduce cost by 20%+ without losing productivity.
"""
        return prompt
