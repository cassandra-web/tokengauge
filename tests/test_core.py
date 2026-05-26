"""Tests for TokenGauge — AI token usage analyzer."""

import json
import tempfile
import os
from datetime import datetime, timedelta

from tokengauge.core.tracker import TokenTracker, SessionUsage, DailySummary
from tokengauge.core.analyzer import AnomalyDetector, Anomaly, OptimizationTip
from tokengauge.core.budget import BudgetManager, BudgetConfig, BudgetAlert
from tokengauge.adapters import ADAPTERS, ClaudeCodeAdapter, HermesAdapter, CursorAdapter


# ─── Fixtures ────────────────────────────────────────────

def _make_claude_log(sessions_data: list[dict]) -> str:
    """Generate a Claude Code JSONL log file."""
    entries = []
    for s in sessions_data:
        for msg in s.get("messages", []):
            entry = {"session_id": s["id"], "timestamp": s["start"]}
            usage = msg.get("usage", {})
            if usage:
                entry["usage"] = {
                    "input_tokens": usage.get("input", 0),
                    "output_tokens": usage.get("output", 0),
                    "total_tokens": usage.get("total", 0),
                }
            if msg.get("tool_use"):
                entry["tool_use"] = True
            entries.append(entry)
    return "\n".join(json.dumps(e) for e in entries)


def _make_hermes_log(sessions_data: list[dict]) -> str:
    """Generate a Hermes Agent JSONL log file."""
    entries = []
    for s in sessions_data:
        for msg in s.get("messages", []):
            entry = {"session_id": s["id"], "timestamp": s["start"]}
            usage = msg.get("usage", {})
            if usage:
                entry["usage"] = {
                    "prompt_tokens": usage.get("input", 0),
                    "completion_tokens": usage.get("output", 0),
                    "total_tokens": usage.get("total", 0),
                }
            if msg.get("tool_calls"):
                entry["tool_calls"] = msg["tool_calls"]
            entries.append(entry)
    return "\n".join(json.dumps(e) for e in entries)


def _make_cursor_log(sessions_data: list[dict]) -> str:
    """Generate a Cursor JSONL log file."""
    entries = []
    for s in sessions_data:
        for msg in s.get("messages", []):
            entry = {
                "sessionId": s["id"],
                "timestamp": s["start"],
            }
            usage = msg.get("usage", {})
            if usage:
                entry["usage"] = {
                    "inputTokens": usage.get("input", 0),
                    "outputTokens": usage.get("output", 0),
                    "totalTokens": usage.get("total", 0),
                }
            if msg.get("toolCalls"):
                entry["toolCalls"] = msg["toolCalls"]
            entries.append(entry)
    return "\n".join(json.dumps(e) for e in entries)


# ─── Test TokenTracker ────────────────────────────────────

class TestTokenEstimation:
    """Token estimation from raw text."""

    def test_empty_text(self):
        assert TokenTracker.estimate_tokens("") == 0

    def test_short_text(self):
        # "Hello world" = 11 chars, 11/4 = 2 tokens minimum
        tokens = TokenTracker.estimate_tokens("Hello world")
        assert tokens == 2  # 11/4 = 2.75 -> int = 2, but max(1, 2) = 2

    def test_long_text(self):
        text = "The quick brown fox jumps over the lazy dog. " * 20
        expected = len(text) // 4
        assert TokenTracker.estimate_tokens(text) == expected

    def test_typical_message(self):
        # ~200 char code message
        msg = "def calculate(a, b):\n    result = a + b * 2\n    if result > 100:\n        return result / 2\n    return result"
        tokens = TokenTracker.estimate_tokens(msg)
        assert 25 <= tokens <= 35


class TestSessionUsage:
    """SessionUsage dataclass."""

    def test_basic_session(self):
        s = SessionUsage(
            session_id="abc123",
            agent="claude-code",
            started_at=datetime.now(),
            input_tokens=5000,
            output_tokens=1000,
            total_tokens=6000,
        )
        assert s.session_id == "abc123"
        assert s.agent == "claude-code"
        assert s.total_tokens == 6000

    def test_cost_estimation(self):
        s = SessionUsage(
            session_id="test",
            agent="claude-code",
            started_at=datetime.now(),
            input_tokens=500_000,
            output_tokens=100_000,
            total_tokens=600_000,
        )
        # Claude: $3/1M input + $15/1M output
        expected = (500_000 * 3.0 + 100_000 * 15.0) / 1_000_000
        assert s.cost_estimate == expected

    def test_hermes_cost(self):
        s = SessionUsage(
            session_id="test",
            agent="hermes",
            started_at=datetime.now(),
            input_tokens=1_000_000,
            output_tokens=500_000,
            total_tokens=1_500_000,
        )
        # Hermes: $2/1M input + $8/1M output
        expected = (1_000_000 * 2.0 + 500_000 * 8.0) / 1_000_000
        assert s.cost_estimate == expected


class TestTrackerParsing:
    """TokenTracker log parsing."""

    def test_parse_empty(self):
        tracker = TokenTracker()
        sessions = tracker.parse_jsonl_log("/dev/null", "claude-code")
        assert sessions == []

    def test_claude_code_adapter(self):
        today = datetime.now().isoformat()
        log = _make_claude_log([{
            "id": "session-1",
            "start": today,
            "messages": [
                {"usage": {"input": 500, "output": 100, "total": 600}},
                {"usage": {"input": 300, "output": 200, "total": 500}},
                {"usage": {"input": 200, "output": 50, "total": 250}, "tool_use": True},
            ]
        }])

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(log)
            f.flush()
            adapter = ClaudeCodeAdapter()
            sessions = adapter.parse_log(f.name)

        os.unlink(f.name)
        assert len(sessions) == 1
        s = sessions[0]
        assert s.input_tokens == 1000
        assert s.output_tokens == 350
        assert s.total_tokens == 1350
        assert s.tool_calls == 1

    def test_hermes_adapter(self):
        today = datetime.now().isoformat()
        log = _make_hermes_log([{
            "id": "hermes-session-1",
            "start": today,
            "messages": [
                {"usage": {"input": 1000, "output": 500, "total": 1500}},
                {"usage": {"input": 800, "output": 300, "total": 1100}, "tool_calls": ["read", "write"]},
            ]
        }])

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(log)
            f.flush()
            adapter = HermesAdapter()
            sessions = adapter.parse_log(f.name)

        os.unlink(f.name)
        assert len(sessions) == 1
        s = sessions[0]
        assert s.input_tokens == 1800
        assert s.output_tokens == 800
        assert s.total_tokens == 2600
        assert s.tool_calls == 2

    def test_cursor_adapter(self):
        today = datetime.now().isoformat()
        log = _make_cursor_log([{
            "id": "cursor-abc",
            "start": today,
            "messages": [
                {"usage": {"input": 2000, "output": 300, "total": 2300}},
            ]
        }])

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
            f.write(log)
            f.flush()
            adapter = CursorAdapter()
            sessions = adapter.parse_log(f.name)

        os.unlink(f.name)
        assert len(sessions) == 1
        s = sessions[0]
        assert s.input_tokens == 2000
        assert s.output_tokens == 300
        assert s.total_tokens == 2300


class TestDailySummaries:
    """Daily summary aggregation."""

    def test_empty(self):
        tracker = TokenTracker()
        summaries = tracker.get_daily_summaries()
        assert summaries == []

    def test_single_session(self):
        tracker = TokenTracker()
        s = SessionUsage(
            session_id="test",
            agent="claude-code",
            started_at=datetime.now(),
            input_tokens=10000,
            output_tokens=5000,
            total_tokens=15000,
        )
        tracker.sessions[s.session_id] = s

        summaries = tracker.get_daily_summaries()
        assert len(summaries) == 1
        assert summaries[0].total_tokens == 15000
        assert summaries[0].sessions == 1

    def test_multi_day(self):
        tracker = TokenTracker()
        today = datetime.now()
        for i in range(3):
            day = today - timedelta(days=i)
            s = SessionUsage(
                session_id=f"day-{i}",
                agent="claude-code",
                started_at=day,
                input_tokens=10000,
                output_tokens=5000,
                total_tokens=15000,
            )
            tracker.sessions[s.session_id] = s

        summaries = tracker.get_daily_summaries()
        assert len(summaries) == 3

    def test_agent_breakdown(self):
        tracker = TokenTracker()
        for agent in ["claude-code", "hermes", "cursor"]:
            for i in range(2):
                s = SessionUsage(
                    session_id=f"{agent}-{i}",
                    agent=agent,
                    started_at=datetime.now(),
                    total_tokens=10000,
                )
                tracker.sessions[s.session_id] = s

        breakdown = tracker.get_agent_breakdown()
        assert breakdown["claude-code"] == 20000
        assert breakdown["hermes"] == 20000
        assert breakdown["cursor"] == 20000


# ─── Test AnomalyDetector ─────────────────────────────────

class TestAnomalyDetection:
    """Anomaly detection logic."""

    def test_no_anomalies_with_low_data(self):
        tracker = TokenTracker()
        detector = AnomalyDetector(tracker)
        spikes = detector.detect_spikes()
        assert spikes == []

    def test_spike_detection(self):
        tracker = TokenTracker()
        today = datetime.now()

        # Normal days
        for i in range(5):
            day = today - timedelta(days=i + 2)
            s = SessionUsage(
                session_id=f"normal-{i}",
                agent="claude-code",
                started_at=day,
                input_tokens=10000,
                output_tokens=5000,
                total_tokens=15000,
            )
            tracker.sessions[s.session_id] = s

        # Spike day (3x normal)
        spike_day = today - timedelta(days=1)
        s = SessionUsage(
            session_id="spike",
            agent="claude-code",
            started_at=spike_day,
            input_tokens=50000,
            output_tokens=5000,
            total_tokens=55000,  # 3.6x normal
        )
        tracker.sessions[s.session_id] = s

        detector = AnomalyDetector(tracker)
        spikes = detector.detect_spikes(days=7)

        assert len(spikes) >= 1
        spike = spikes[0]
        assert spike.severity in ("high", "medium")
        assert spike.category == "spike"

    def test_waste_detection(self):
        tracker = TokenTracker()
        today = datetime.now()

        # High input-per-session day
        s = SessionUsage(
            session_id="waste-session",
            agent="claude-code",
            started_at=today,
            input_tokens=80_000,  # Very high input
            output_tokens=5_000,
            total_tokens=85_000,
            message_count=5,
        )
        tracker.sessions[s.session_id] = s

        detector = AnomalyDetector(tracker)
        waste = detector.detect_waste(days=7)

        assert len(waste) >= 1
        w = waste[0]
        assert w.category == "waste"


class TestOptimizationTips:
    """Optimization tip generation."""

    def test_generates_all_tips(self):
        tracker = TokenTracker()
        detector = AnomalyDetector(tracker)
        tips = detector.get_optimization_tips()
        assert len(tips) == 5
        categories = {t.category for t in tips}
        assert "context" in categories
        assert "tool_output" in categories
        assert "model_selection" in categories


class TestMiMoIntegration:
    """MiMo prompt generation."""

    def test_explain_to_mimo(self):
        tracker = TokenTracker()
        for i in range(3):
            s = SessionUsage(
                session_id=f"mimo-{i}",
                agent="claude-code",
                started_at=datetime.now() - timedelta(days=i),
                input_tokens=10000,
                output_tokens=5000,
                total_tokens=15000,
            )
            tracker.sessions[s.session_id] = s

        detector = AnomalyDetector(tracker)
        prompt = detector.explain_to_mimo()
        assert "7-Day Usage" in prompt
        assert "Agent Breakdown" in prompt
        assert "Total Cost" in prompt


# ─── Test BudgetManager ───────────────────────────────────

class TestBudgetManager:
    """Budget management and alerts."""

    def test_budget_status(self):
        tracker = TokenTracker()
        s = SessionUsage(
            session_id="budget-test",
            agent="claude-code",
            started_at=datetime.now(),
            input_tokens=500_000,
            output_tokens=100_000,
            total_tokens=600_000,
        )
        tracker.sessions[s.session_id] = s

        config = BudgetConfig(monthly_limit_usd=50.0)
        mgr = BudgetManager(tracker, config)
        status = mgr.get_status()

        assert status["monthly_limit"] == 50.0
        assert status["current_spend"] > 0
        assert "utilization_pct" in status

    def test_under_budget_no_alerts(self):
        tracker = TokenTracker()
        config = BudgetConfig(monthly_limit_usd=200.0)
        mgr = BudgetManager(tracker, config)
        alerts = mgr.check_budget()
        assert alerts == []

    def test_over_50_percent_alert(self):
        tracker = TokenTracker()
        # Generate ~$130 in spending at Claude rates
        s = SessionUsage(
            session_id="alert-test",
            agent="claude-code",
            started_at=datetime.now(),
            input_tokens=30_000_000,   # $90
            output_tokens=3_000_000,   # $45
            total_tokens=33_000_000,   # $135 total
        )
        tracker.sessions[s.session_id] = s

        config = BudgetConfig(monthly_limit_usd=200.0)
        mgr = BudgetManager(tracker, config)
        alerts = mgr.check_budget()

        assert len(alerts) > 0
        assert alerts[0].level in ("info", "warning", "critical")

    def test_daily_limit(self):
        tracker = TokenTracker()
        # $8 daily spend (over $5 limit)
        s = SessionUsage(
            session_id="daily-test",
            agent="claude-code",
            started_at=datetime.now(),
            input_tokens=1_000_000,  # $3
            output_tokens=400_000,   # $6
            total_tokens=1_400_000,  # $9
        )
        tracker.sessions[s.session_id] = s

        config = BudgetConfig(monthly_limit_usd=200.0, daily_limit_usd=5.0)
        mgr = BudgetManager(tracker, config)
        alerts = mgr.check_budget()

        daily_alerts = [a for a in alerts if "daily" in a.message.lower()]
        assert len(daily_alerts) >= 1


class TestAdapterRegistry:
    """Adapter registry."""

    def test_all_adapters_registered(self):
        assert "claude-code" in ADAPTERS
        assert "hermes" in ADAPTERS
        assert "cursor" in ADAPTERS

    def test_adapter_types(self):
        assert issubclass(ADAPTERS["claude-code"], ClaudeCodeAdapter)
        assert issubclass(ADAPTERS["hermes"], HermesAdapter)
        assert issubclass(ADAPTERS["cursor"], CursorAdapter)
