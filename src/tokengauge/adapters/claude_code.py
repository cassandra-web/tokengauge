"""
Claude Code adapter — parse Claude Code session logs for token tracking.
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from .base import AgentAdapter
from ..core.tracker import TokenTracker, SessionUsage


class ClaudeCodeAdapter(AgentAdapter):
    """Parse Claude Code conversation logs."""

    agent_name = "claude-code"

    def parse_log(self, path: str) -> list[SessionUsage]:
        """Parse Claude Code JSONL log file."""
        sessions = []
        current = None
        message_count = 0

        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                # Claude Code sessions are one-per-file typically
                session_id = entry.get("session_id", Path(path).stem)
                if current is None:
                    current = SessionUsage(
                        session_id=session_id,
                        agent=self.agent_name,
                        started_at=datetime.fromisoformat(
                            entry.get("timestamp", datetime.now().isoformat())
                        ),
                    )
                    self.tracker.sessions[session_id] = current

                message_count += 1
                current.message_count = message_count

                if "usage" in entry:
                    u = entry["usage"]
                    current.input_tokens += u.get("input_tokens", 0)
                    current.output_tokens += u.get("output_tokens", 0)
                    current.total_tokens += u.get(
                        "total_tokens",
                        u.get("input_tokens", 0) + u.get("output_tokens", 0)
                    )

                if "tool_use" in entry:
                    current.tool_calls += 1

        if current:
            sessions.append(current)

        return sessions
