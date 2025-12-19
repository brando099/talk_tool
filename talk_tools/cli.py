from __future__ import annotations

import argparse
from typing import Iterable, Optional

from talk_tools import get_version


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(description="Talk Tools command line entrypoint.")
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show the installed talk-tools version.",
    )
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    """Parse command line arguments and execute the requested action."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(get_version())
        return 0

    parser.print_help()
    return 0


__all__ = ["main"]
