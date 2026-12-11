"""
BaseTool — abstract base class for all tool implementations.

Each tool is a self-contained unit with:
  - Static metadata (name, description, permissions, risk level)
  - A single execute() method that takes a typed Pydantic input
    and returns a ToolResult

Agents call tools through the ToolExecutor, never directly.
"""
from __future__ import annotations

import abc
from typing import Any, Type

from pydantic import BaseModel

from app.tools.schemas import ToolMetadata, ToolResult


class BaseTool(abc.ABC):
    """
    Abstract base for all tools.

    Subclasses must define:
      - metadata class variable (ToolMetadata)
      - execute() method

    Tools must be stateless — all state comes through the input model.
    """

    metadata: ToolMetadata  # must be overridden by each subclass

    @abc.abstractmethod
    async def execute(self, input_data: BaseModel) -> ToolResult:
        """
        Execute the tool with the given typed input.

        Implementations should:
        1. Perform the operation.
        2. Return ToolResult(status=SUCCESS, data=...).
        3. On error: raise — the ToolExecutor wraps errors into ToolResult(FAILED).

        Implementations must NOT catch unrecoverable errors silently.
        """

    @property
    def name(self) -> str:
        return self.metadata.name

    @property
    def description(self) -> str:
        return self.metadata.description

    def to_function_schema(self) -> dict[str, Any]:
        """
        Returns an OpenAI function-calling compatible schema dict.
        Used when registering tools with an LLM.
        """
        return {
            "type": "function",
            "function": {
                "name": self.metadata.name,
                "description": self.metadata.description,
                "parameters": self.metadata.input_schema,
            },
        }
