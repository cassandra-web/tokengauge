"""
Cursor adapter — parse Cursor IDE conversation logs for token tracking.
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from .base import AgentAdapter
from ..core.tracker import TokenTracker, SessionUsage


class CursorAdapter(AgentAdapter):
    """Parse Cursor IDE session logs."""

    agent_name = "cursor"

    def parse_log(self, path: str) -> list[SessionUsage]:
        """Parse Cursor JSON log file."""
        sessions = []
        current = None

        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                session_id = entry.get("sessionId", Path(path).stem)

                if current is None or current.session_id != session_id:
                    if current:
                        sessions.append(current)

                    current = SessionUsage(
                        session_id=session_id,
                        agent=self.agent_name,
                        started_at=datetime.fromisoformat(
                            entry.get("timestamp", datetime.now().isoformat())
                        ),
                    )
                    self.tracker.sessions[session_id] = current

                if current and "usage" in entry:
                    u = entry["usage"]
                    current.input_tokens += u.get("inputTokens", 0)
                    current.output_tokens += u.get("outputTokens", 0)
                    current.total_tokens += u.get("totalTokens", 0)
                    current.message_count += 1

                if current and entry.get("toolCalls"):
                    current.tool_calls += len(entry["toolCalls"])

        if current:
            sessions.append(current)

        return sessions
