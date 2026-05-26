"""Adapter interfaces for AI coding agents."""

from .base import AgentAdapter
from .claude_code import ClaudeCodeAdapter
from .hermes import HermesAdapter
from .cursor import CursorAdapter

ADAPTERS: dict[str, type[AgentAdapter]] = {
    "claude-code": ClaudeCodeAdapter,
    "hermes": HermesAdapter,
    "cursor": CursorAdapter,
}

__all__ = ["AgentAdapter", "ClaudeCodeAdapter", "HermesAdapter", "CursorAdapter", "ADAPTERS"]
