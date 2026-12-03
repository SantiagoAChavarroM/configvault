"""Command-line interface: `configvault <command>`.

Exit codes: 0 everything worked, 1 at least one device failed,
2 invalid inventory, credentials or arguments.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .collector import fetch_all
from .credentials import CredentialsError, load_credentials
from .inventory import InventoryError, load_inventory
from .models import Device

# ---------------------------------------------------------------- arguments


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="configvault",
        description="Back up network device configurations over SSH and keep their history in Git.",
    )
    parser.add_argument("--version", action="version", version=f"configvault {__version__}")

    # Options shared by every command that talks to devices.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-i", "--inventory", default="inventory.yaml", help="device inventory (YAML)")
    common.add_argument("--env-file", default=".env", help="file with the SSH credentials (default: .env)")
    common.add_argument("-d", "--device", action="append", metavar="NAME", help="only this device (repeatable)")
    common.add_argument("--timeout", type=float, default=15.0, help="SSH timeout in seconds (default: 15)")

    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    fetch = commands.add_parser(
        "fetch", parents=[common], help="read the running configuration and print it or save it to a folder"
    )
    fetch.add_argument("-o", "--output", metavar="DIR", help="save one <device>.cfg file per device here")
    return parser


# ---------------------------------------------------------------- commands


def _select(devices: tuple[Device, ...], names: list[str] | None) -> tuple[Device, ...]:
    if not names:
        return devices
    unknown = sorted(set(names) - {d.name for d in devices})
    if unknown:
        raise InventoryError(f"Not in the inventory: {', '.join(unknown)}")
    return tuple(d for d in devices if d.name in names)


def cmd_fetch(args: argparse.Namespace, devices: tuple[Device, ...]) -> int:
    results = fetch_all(devices, load_credentials(args.env_file), args.timeout)
    output = Path(args.output) if args.output else None
    if output:
        output.mkdir(parents=True, exist_ok=True)

    for r in results:
        if not r.ok:
            print(f"{r.device}: FAILED - {r.error}", file=sys.stderr)
        elif output:
            path = output / f"{r.device}.cfg"
            path.write_text(r.config, encoding="utf-8")
            print(f"{r.device}: {len(r.config.splitlines())} lines saved to {path} ({r.duration_s}s)")
        else:
            print(f"===== {r.device} =====\n{r.config}")
    return 0 if all(r.ok for r in results) else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        devices = _select(load_inventory(args.inventory), args.device)
        return cmd_fetch(args, devices)
    except (InventoryError, CredentialsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
