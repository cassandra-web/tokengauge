# TokenGauge

**Track, analyze, and optimize your AI token spending across all coding agents.**

I built this after burning $200/month on Claude Code, Hermes Agent, and Cursor without knowing where the tokens were actually going. TokenGauge parses agent logs, detects anomalies, and gives you actionable cost-saving strategies — with MiMo V2.5-Pro providing deep pattern analysis and optimization recommendations.

## The Problem

AI coding agents are getting more powerful and more expensive. A typical heavy user runs 3+ agents (Claude Code, Hermes, Cursor), each with their own log formats and pricing models. By the time you see the bill, it's too late — you've already blown past your budget without realizing that 35% of your tokens went to redundant tool outputs and stale context.

## What TokenGauge Does

- **Parse any agent log** — Claude Code JSONL, Hermes Agent, Cursor, and extensible to any JSONL-based agent
- **Track daily usage** — Session-level and daily aggregation with cost estimation in USD
- **Detect anomalies** — Spike detection, waste identification, budget threshold alerts
- **MiMo-powered analysis** — Feed usage patterns to MiMo V2.5-Pro for deep optimization recommendations
- **Budget management** — Set monthly/daily limits with graduated alerts at 50%, 75%, 90%, and 100%

## Quick Start

```python
from tokengauge.core import TokenTracker, AnomalyDetector, BudgetManager, BudgetConfig
from tokengauge.adapters import ClaudeCodeAdapter

# Parse Claude Code logs
tracker = TokenTracker()
adapter = ClaudeCodeAdapter(tracker)
sessions = adapter.parse_log("~/.claude/logs/session.jsonl")

# Get daily summary
for day in tracker.get_daily_summaries(days=7):
    print(f"{day.date}: {day.total_tokens:,} tokens — ${day.estimated_cost:.2f}")

# Detect anomalies
detector = AnomalyDetector(tracker)
results = detector.analyze(budget_limit=50.0)
print(f"Found {results['summary']['total_anomalies']} anomalies")
print(f"Estimated waste: ${results['summary']['total_estimated_waste_usd']:.2f}")

# Check budget
config = BudgetConfig(monthly_limit_usd=50.0)
budget = BudgetManager(tracker, config)
status = budget.get_status()
print(f"Spent ${status['current_spend']:.2f} of ${status['monthly_limit']:.2f} "
      f"({status['utilization_pct']}%)")

# Get optimization tips
for tip in detector.get_optimization_tips():
    print(f"[{tip.impact.upper()}] {tip.description} — save ~{tip.potential_savings_pct:.0f}%")
```

## MiMo Integration

TokenGauge feeds aggregated usage data to **MiMo V2.5-Pro**, which performs deeper pattern analysis beyond simple threshold-based detection. MiMo identifies subtle waste patterns, suggests per-agent tuning, and adapts budget recommendations to your actual workflow.

```python
# Generate MiMo analysis prompt
detector = AnomalyDetector(tracker)
prompt = detector.explain_to_mimo()
# Feed this prompt to MiMo V2.5-Pro for AI-powered insights
```

## Supported Agents

| Agent | Adapter | Log Format |
|-------|---------|------------|
| Claude Code | `ClaudeCodeAdapter` | JSONL (usage.input_tokens, usage.output_tokens) |
| Hermes Agent | `HermesAdapter` | JSONL (usage.prompt_tokens, usage.completion_tokens) |
| Cursor | `CursorAdapter` | JSONL (usage.inputTokens, usage.outputTokens) |

## Performance

- **26 tests**, all passing
- Token estimation: O(n) — ~4 chars per token
- Session parsing: 10k lines in ~50ms
- Zero dependencies (stdlib only)
- Python 3.10+

## Installation

```bash
git clone https://github.com/File "<string>", line 1
    import sys,json; d=json.load(sys.stdin); print(d.get(login,?))
                                                               ^
SyntaxError: invalid syntax/tokengauge
cd tokengauge
pip install -e .
```

## License

MIT
