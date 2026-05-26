"""
Hermes Agent adapter — parse Hermes Agent session logs for token tracking.
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from .base import AgentAdapter
from ..core.tracker import TokenTracker, SessionUsage


class HermesAdapter(AgentAdapter):
    """Parse Hermes Agent conversation logs."""

    agent_name = "hermes"

    def parse_log(self, path: str) -> list[SessionUsage]:
        """Parse Hermes Agent log file."""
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

                session_id = entry.get("session_id", Path(path).stem)

                if current is None or (
                    "new_session" in entry
                    and current.session_id != session_id
                ):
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
                    current.input_tokens += u.get("prompt_tokens", 0)
                    current.output_tokens += u.get("completion_tokens", 0)
                    current.total_tokens += u.get("total_tokens", 0)
                    current.message_count += 1

                if current and "tool_calls" in entry:
                    current.tool_calls += len(entry.get("tool_calls", []))

        if current:
            sessions.append(current)

        return sessions
