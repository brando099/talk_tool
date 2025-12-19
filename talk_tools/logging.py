"""轻量日志封装，统一格式、级别与落盘路径。"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

DEFAULT_FORMAT = "[%(asctime)s] %(levelname)s %(name)s: %(message)s"
DEFAULT_LOG_DIR = Path(__file__).resolve().parents[1] / "logs"
DEFAULT_LOG_FILE = DEFAULT_LOG_DIR / "talk_tools.log"


def setup_logging(
    level: str | None = None,
    fmt: str = DEFAULT_FORMAT,
    log_file: str | Path | None = None,
) -> None:
    """
    初始化全局日志配置。

    - level: 默认读取环境变量 TALK_TOOLS_LOG_LEVEL，否则 INFO。
    - log_file: 默认读取 TALK_TOOLS_LOG_FILE，否则落盘到项目根 logs/talk_tools.log。
    """
    chosen_level = (level or os.getenv("TALK_TOOLS_LOG_LEVEL") or "DEBUG").upper()
    env_log_file = os.getenv("TALK_TOOLS_LOG_FILE")

    if log_file is None and env_log_file:
        log_file = Path(env_log_file)
    if log_file is None:
        log_file = DEFAULT_LOG_FILE

    handlers: list[logging.Handler] = []

    # 控制台输出
    console_handler = logging.StreamHandler()
    console_handler.setLevel(chosen_level)
    console_handler.setFormatter(logging.Formatter(fmt))
    handlers.append(console_handler)

    # 文件输出
    log_file = Path(log_file)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(chosen_level)
    file_handler.setFormatter(logging.Formatter(fmt))
    handlers.append(file_handler)

    root = logging.getLogger()
    if root.handlers:
        root.setLevel(chosen_level)
        for handler in root.handlers:
            handler.setLevel(chosen_level)
        return

    logging.basicConfig(level=chosen_level, handlers=handlers)


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """获取模块级 logger。"""
    return logging.getLogger(name)


__all__ = ["setup_logging", "get_logger", "DEFAULT_LOG_FILE", "DEFAULT_LOG_DIR"]
