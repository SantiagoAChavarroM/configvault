"""Command-line interface: `configvault <command>`."""

from __future__ import annotations

import argparse
import sys

from . import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="configvault",
        description="Back up network device configurations over SSH and keep their history in Git.",
    )
    parser.add_argument("--version", action="version", version=f"configvault {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
