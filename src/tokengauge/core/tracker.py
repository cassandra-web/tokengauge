"""
Token tracking engine — parse conversation logs, count tokens,
and build usage history across sessions.
"""

import re
import json
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict
from pathlib import Path
from typing import Optional


@dataclass
class SessionUsage:
    """Token usage for a single session."""
    session_id: str
    agent: str  # claude-code, hermes, cursor
    started_at: datetime
    ended_at: Optional[datetime] = None
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    message_count: int = 0
    tool_calls: int = 0

    @property
    def cost_estimate(self) -> float:
        """Estimate cost in USD based on common pricing tiers."""
        rates = {
            "claude-code": (3.0, 15.0),    # $3/$15 per 1M tokens
            "hermes": (2.0, 8.0),           # $2/$8
            "cursor": (2.0, 10.0),          # $2/$10
        }
        in_rate, out_rate = rates.get(self.agent, (2.0, 8.0))
        return (self.input_tokens * in_rate + self.output_tokens * out_rate) / 1_000_000


@dataclass
class DailySummary:
    """Aggregated usage for a single day."""
    date: str
    sessions: int = 0
    total_input: int = 0
    total_output: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0
    agents_used: set = field(default_factory=set)


class TokenTracker:
    """Track token usage from AI agent conversation logs."""

    # Patterns for different agent log formats
    PATTERNS = {
        "claude-code": {
            "input": r"input_tokens[:\s]+(\d+)",
            "output": r"output_tokens[:\s]+(\d+)",
            "total": r"total_tokens[:\s]+(\d+)",
            "session_start": r"session[:\s]+(\S+)",
        },
        "hermes": {
            "input": r"prompt_tokens[:\s]+(\d+)",
            "output": r"completion_tokens[:\s]+(\d+)",
            "total": r"total_tokens[:\s]+(\d+)",
            "session_start": r"session[:\s]+(\S+)",
        },
        "cursor": {
            "input": r'"inputTokens":\s*(\d+)',
            "output": r'"outputTokens":\s*(\d+)',
            "total": r'"totalTokens":\s*(\d+)',
            "session_start": r'"sessionId":\s*"(\S+)"',
        },
    }

    # Token estimation: ~4 chars per token for English text
    CHARS_PER_TOKEN = 4.0

    def __init__(self):
        self.sessions: dict[str, SessionUsage] = {}

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Quick token estimation based on character count."""
        if not text:
            return 0
        return max(1, int(len(text) / TokenTracker.CHARS_PER_TOKEN))

    def parse_jsonl_log(self, path: str, agent: str) -> list[SessionUsage]:
        """Parse JSONL-formatted agent logs."""
        sessions = []
        current_session = None

        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                # Track session boundaries
                if "session_id" in entry or "sessionId" in entry:
                    sid = entry.get("session_id") or entry.get("sessionId")
                    if current_session and current_session.session_id != sid:
                        sessions.append(current_session)
                    if sid not in self.sessions:
                        current_session = SessionUsage(
                            session_id=sid,
                            agent=agent,
                            started_at=datetime.fromisoformat(
                                entry.get("timestamp", datetime.now().isoformat())
                            ),
                        )
                        self.sessions[sid] = current_session

                if current_session:
                    current_session.message_count += 1
                    if "usage" in entry:
                        u = entry["usage"]
                        current_session.input_tokens += u.get("input_tokens", 0)
                        current_session.output_tokens += u.get("output_tokens", 0)
                        current_session.total_tokens += u.get("total_tokens", 0)
                    if "tool_calls" in entry:
                        current_session.tool_calls += len(entry["tool_calls"])

        if current_session:
            sessions.append(current_session)

        return sessions

    def parse_text_log(self, path: str, agent: str) -> list[SessionUsage]:
        """Parse plain-text agent logs using regex patterns."""
        patterns = self.PATTERNS.get(agent)
        if not patterns:
            raise ValueError(f"Unknown agent: {agent}")

        sessions = []
        current_session = None
        content = Path(path).read_text()

        for line in content.splitlines():
            # Session start
            m = re.search(patterns["session_start"], line)
            if m:
                if current_session:
                    sessions.append(current_session)
                sid = m.group(1)
                current_session = SessionUsage(
                    session_id=sid,
                    agent=agent,
                    started_at=datetime.now(),
                )
                self.sessions[sid] = current_session
                continue

            if current_session:
                m_in = re.search(patterns["input"], line)
                m_out = re.search(patterns["output"], line)
                m_total = re.search(patterns["total"], line)

                if m_in:
                    current_session.input_tokens += int(m_in.group(1))
                if m_out:
                    current_session.output_tokens += int(m_out.group(1))
                if m_total:
                    current_session.total_tokens += int(m_total.group(1))

        if current_session:
            sessions.append(current_session)

        return sessions

    def get_daily_summaries(self, days: int = 7) -> list[DailySummary]:
        """Aggregate usage into daily summaries."""
        daily: dict[str, DailySummary] = {}

        for session in self.sessions.values():
            day = session.started_at.strftime("%Y-%m-%d")
            if day not in daily:
                daily[day] = DailySummary(date=day)
            s = daily[day]
            s.sessions += 1
            s.total_input += session.input_tokens
            s.total_output += session.output_tokens
            s.total_tokens += session.total_tokens
            s.estimated_cost += session.cost_estimate
            s.agents_used.add(session.agent)

        # Return last N days sorted
        result = sorted(daily.values(), key=lambda x: x.date, reverse=True)
        return result[:days]

    def get_total_cost(self) -> float:
        """Get total estimated cost across all sessions."""
        return sum(s.cost_estimate for s in self.sessions.values())

    def get_agent_breakdown(self) -> dict[str, int]:
        """Get token breakdown by agent."""
        breakdown: dict[str, int] = defaultdict(int)
        for session in self.sessions.values():
            breakdown[session.agent] += session.total_tokens
        return dict(breakdown)
