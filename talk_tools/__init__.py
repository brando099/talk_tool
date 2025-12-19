"""Talk Tools 包入口，暴露公共 API。"""

from importlib import metadata


def get_version() -> str:
    """返回安装包版本，开发环境不可用时回退为 '0.0.0'。"""
    try:
        return metadata.version("talk_tools")
    except metadata.PackageNotFoundError:  # 本地源码树
        return "0.0.0"


__all__ = ["get_version"]
