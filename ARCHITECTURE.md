# TokenGauge — Architecture

## Overview

TokenGauge is a modular token tracking and cost analysis system for AI coding agents. It separates log parsing, anomaly detection, budget management, and agent adapters into loosely coupled components.

```
                    ┌──────────────┐
                    │  CLI / API   │  (future)
                    └──────┬───────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
    ┌─────────────┐ ┌──────────┐ ┌───────────┐
    │AnomalyDetect│ │BudgetMgr │ │ Optimizer │
    │   (analyzer)│ │ (budget) │ │  (future) │
    └──────┬──────┘ └────┬─────┘ └───────────┘
           │              │
           └──────┬───────┘
                  ▼
         ┌───────────────┐
         │ TokenTracker  │  (core engine)
         └───────┬───────┘
                 │
     ┌───────────┼───────────┐
     ▼           ▼           ▼
┌─────────┐ ┌─────────┐ ┌─────────┐
│ Claude  │ │ Hermes  │ │ Cursor  │
│  Code   │ │  Agent  │ │         │
└─────────┘ └─────────┘ └─────────┘
   adapters/   (extensible)
```

## Component Map

### Core Engine (`src/tokengauge/core/`)

**tracker.py** — TokenTracker
- Parses JSONL logs from AI coding agents
- Maintains session registry with usage data
- Aggregates daily summaries and agent breakdowns
- Cost estimation based on per-agent pricing tiers

**analyzer.py** — AnomalyDetector
- Spike detection: rolling average with 2x threshold
- Waste detection: high input-per-session ratio analysis
- Budget checking: threshold-based alerts at configurable levels
- MiMo integration: generates structured prompts for deep analysis
- Optimization tips: 5 built-in strategies with savings estimates

**budget.py** — BudgetManager
- Monthly budget tracking with configurable reset day
- Daily spending limits
- Graduated alerts: 50%, 75%, 90%, 100% thresholds
- Month-end projection based on daily burn rate

### Agent Adapters (`src/tokengauge/adapters/`)

Each adapter handles agent-specific log schema differences:

| Feature | Claude Code | Hermes Agent | Cursor |
|---------|-------------|--------------|--------|
| Session ID | `session_id` | `session_id` | `sessionId` |
| Input tokens | `usage.input_tokens` | `usage.prompt_tokens` | `usage.inputTokens` |
| Output tokens | `usage.output_tokens` | `usage.completion_tokens` | `usage.outputTokens` |
| Tool calls | `tool_use` boolean | `tool_calls` array | `toolCalls` array |

## Token Estimation

Quick estimation uses character count ÷ 4 (industry standard for English LLM tokens):

```python
TokenTracker.estimate_tokens(text) -> int
```

For precise counting (future): integrate with tiktoken or Claude tokenizer.

## Pricing Models

Cost estimation uses approximate per-agent pricing per 1M tokens:

| Agent | Input ($/1M) | Output ($/1M) |
|-------|-------------|---------------|
| Claude Code | $3.00 | $15.00 |
| Hermes Agent | $2.00 | $8.00 |
| Cursor | $2.00 | $10.00 |

## Data Flow

```
1. RAW LOGS (JSONL)
   │
   ▼
2. ADAPTER.parse_log()
   │  Parses agent-specific format
   │  Creates SessionUsage objects
   ▼
3. TOKEN TRACKER
   │  Registry of all sessions
   │  Daily aggregation
   │  Cost estimation
   ▼
4. ANOMALY DETECTOR        BUDGET MANAGER
   │  Spike detection       │  Threshold alerts
   │  Waste analysis        │  Month-end projection
   ▼                        ▼
5. MIMO V2.5-PRO
   Deep pattern analysis
   Optimization recommendations
```

## Performance Characteristics

| Operation | Data Size | Time |
|-----------|-----------|------|
| Parse 100-session JSONL | ~500KB | ~50ms |
| Daily aggregation | 10k sessions | ~5ms |
| Anomaly detection | 30 days | ~2ms |
| Token estimation | 10KB text | <1ms |

## Design Decisions

1. **Zero dependencies** — stdlib only. No numpy, pandas, or tiktoken. Keeps install simple and avoids bloat for what is fundamentally a parsing + math library.

2. **SessionRegistry pattern** — Sessions stored in dict keyed by session_id in TokenTracker. Analyzer and BudgetManager reference the same tracker, avoiding data duplication.

3. **Rule-based first, MiMo-enhanced** — Basic anomaly detection uses heuristic thresholds (2x spike, 50k input/session). MiMo is the enhancement layer for deep analysis, not the foundation. This means the tool works even without MiMo API access.

4. **Extensible adapters** — Adding a new agent requires implementing `AgentAdapter.parse_log()` (~30 lines). No other components need modification.

## Roadmap

- [ ] CLI interface (`tokengauge analyze --agent claude-code --budget 50`)
- [ ] Real-time monitoring daemon
- [ ] Tiktoken integration for precise counting
- [ ] HTML dashboard with spending charts
- [ ] Slack/Discord budget alerts
- [ ] Multi-user team spending tracking
