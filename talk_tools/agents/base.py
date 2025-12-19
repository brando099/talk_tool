"""Agent 抽象基类，定义统一的对话接口。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class AgentContext:
    """携带环境信息（如用户、会话 ID）的轻量数据结构。"""

    session_id: str
    metadata: dict[str, Any] | None = None


class BaseAgent(Protocol):
    """所有 Agent 实现都应提供 `respond` 接口。"""

    def respond(self, message: str, *, context: AgentContext | None = None) -> str:
        """对输入消息生成回复。"""
        raise NotImplementedError
