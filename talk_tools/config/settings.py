"""简易配置加载器。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass
class Settings:
    """项目运行时配置，保持字段精简。"""

    model: str = "gpt-4o"
    temperature: float = 0.0


def load_settings(path: str | Path | None = None) -> Settings:
    """从 JSON 文件加载配置，缺省时使用默认值。"""
    if path is None:
        return Settings()

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Settings(**data)
