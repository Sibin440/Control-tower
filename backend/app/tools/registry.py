from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
from sqlalchemy.orm import Session

from app.checkpoint.badges import VerifiedBadge
from app.checkpoint.policy_engine import PolicyDecision


ToolHandler = Callable[[Session, dict[str, Any], VerifiedBadge, PolicyDecision], dict[str, Any]]


@dataclass(frozen=True)
class RegisteredTool:
    """Metadata and handler for a tool registered in the ClaimGuard Control Tower."""

    name: str
    description: str
    required_scopes: list[str]
    handler: ToolHandler


class ToolRegistry:
    """Central registry of authorized tools; unregistered tools are always denied."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def get(self, tool_name: str) -> RegisteredTool | None:
        return self._tools.get(tool_name)

    def list_tools(self) -> list[RegisteredTool]:
        return list(self._tools.values())


tool_registry = ToolRegistry()
