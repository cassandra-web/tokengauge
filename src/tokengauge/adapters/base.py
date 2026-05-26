"""
Base adapter interface for AI coding agent log parsing.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from ..core.tracker import TokenTracker, SessionUsage


class AgentAdapter(ABC):
    """Base class for agent-specific log parsers."""

    agent_name: str

    def __init__(self, tracker: Optional[TokenTracker] = None):
        self.tracker = tracker or TokenTracker()

    @abstractmethod
    def parse_log(self, path: str) -> list[SessionUsage]:
        """Parse agent-specific log format into SessionUsage objects."""
        ...

    def estimate_session_cost(self, session: SessionUsage) -> float:
        """Estimate USD cost for a session."""
        return session.cost_estimate

    def get_log_paths(self, base_dir: str) -> list[str]:
        """Discover log files in agent-specific directories."""
        p = Path(base_dir)
        if not p.exists():
            return []
        return [str(f) for f in p.rglob("*.json*") if f.is_file()]
