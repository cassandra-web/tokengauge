"""Example: Using TokenGauge to analyze a Claude Code session."""

import json
import tempfile
import os
from datetime import datetime

from tokengauge.core import TokenTracker, AnomalyDetector, BudgetManager, BudgetConfig
from tokengauge.adapters import ClaudeCodeAdapter


def make_sample_log() -> str:
    """Generate a sample Claude Code log for demonstration."""
    today = datetime.now().isoformat()
    entries = []

    # Simulate 10 messages in a session
    for i in range(10):
        entry = {
            "session_id": "demo-session-001",
            "timestamp": today,
            "message_id": f"msg-{i}",
        }

        # Varying usage per message
        if i < 3:
            # Setup messages — small
            entry["usage"] = {"input_tokens": 500, "output_tokens": 200, "total_tokens": 700}
        elif i < 7:
            # Code-heavy messages — large input (tool outputs)
            entry["usage"] = {"input_tokens": 4000, "output_tokens": 800, "total_tokens": 4800}
            if i % 2 == 0:
                entry["tool_use"] = True
        else:
            # Review messages — medium
            entry["usage"] = {"input_tokens": 2000, "output_tokens": 500, "total_tokens": 2500}

        entries.append(entry)

    return "\n".join(json.dumps(e) for e in entries)


def main():
    # Create sample log
    log_content = make_sample_log()

    with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
        f.write(log_content)
        log_path = f.name

    try:
        # Track tokens
        tracker = TokenTracker()
        adapter = ClaudeCodeAdapter(tracker)
        sessions = adapter.parse_log(log_path)
        session = sessions[0]

        print("=" * 60)
        print("TokenGauge — Session Analysis")
        print("=" * 60)
        print(f"\nSession: {session.session_id}")
        print(f"Messages: {session.message_count}")
        print(f"Input tokens: {session.input_tokens:,}")
        print(f"Output tokens: {session.output_tokens:,}")
        print(f"Total tokens: {session.total_tokens:,}")
        print(f"Estimated cost: ${session.cost_estimate:.4f}")
        print(f"Tool calls: {session.tool_calls}")

        # Anomaly check
        detector = AnomalyDetector(tracker)
        results = detector.analyze(budget_limit=50.0)
        print(f"\n--- Anomaly Report ---")
        print(f"Anomalies: {results['summary']['total_anomalies']}")
        print(f"Severity: {results['summary']['severity']}")
        print(f"Recommendation: {results['summary']['recommendation']}")

        # Budget check
        config = BudgetConfig(monthly_limit_usd=50.0, daily_limit_usd=5.0)
        budget_mgr = BudgetManager(tracker, config)
        status = budget_mgr.get_status()
        print(f"\n--- Budget Status ---")
        print(f"Spent: ${status['current_spend']:.2f} / ${status['monthly_limit']:.2f}")
        print(f"Utilization: {status['utilization_pct']}%")
        print(f"Projected month-end: ${status['projected_month_end']:.2f}")

        # Optimization tips
        tips = detector.get_optimization_tips()
        print(f"\n--- Top 3 Tips ---")
        for tip in tips[:3]:
            savings = f"~{tip.potential_savings_pct:.0f}%"
            print(f"[{tip.impact.upper():6s}] {tip.description}")
            print(f"           Save: {savings} — {tip.implementation[:80]}...")
            print()

        # MiMo prompt (if MiMo API configured)
        print("\n--- MiMo Analysis Prompt (sample) ---")
        prompt = detector.explain_to_mimo()
        print(prompt[:500] + "...")

    finally:
        os.unlink(log_path)


if __name__ == "__main__":
    main()
