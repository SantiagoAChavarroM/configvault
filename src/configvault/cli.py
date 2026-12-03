"""Command-line interface: `configvault <command>`.

Exit codes: 0 everything worked, 1 at least one device failed,
2 invalid inventory, credentials or arguments.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from . import __version__
from .collector import fetch_all
from .credentials import CredentialsError, load_credentials
from .inventory import InventoryError, load_inventory
from .models import Device
from .vault import DRIFT, GitError, Vault, VaultError, approve, check_drift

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

    # Commands that read or write the vault.
    store = argparse.ArgumentParser(add_help=False)
    store.add_argument("--vault", default="vault", metavar="DIR", help="vault repository (default: vault)")

    commands.add_parser(
        "backup", parents=[common, store], help="read every device and commit the configurations that changed"
    )
    history = commands.add_parser("history", parents=[store], help="list the saved versions of a device")
    history.add_argument("name", help="device name")
    diff = commands.add_parser("diff", parents=[store], help="compare two versions (default: the last change)")
    diff.add_argument("name", help="device name")
    diff.add_argument("old", nargs="?", help="older version (default: the previous one)")
    diff.add_argument("new", nargs="?", help="newer version (default: the latest)")
    show = commands.add_parser("show", parents=[store], help="print a saved configuration")
    show.add_argument("name", help="device name")
    show.add_argument("rev", nargs="?", default="HEAD", help="version (default: the latest)")

    approve_cmd = commands.add_parser("approve", parents=[store], help="mark a version of a device as approved")
    approve_cmd.add_argument("name", help="device name")
    approve_cmd.add_argument("rev", nargs="?", default="HEAD", help="version to approve (default: the latest)")
    approve_cmd.add_argument("--by", default=getpass.getuser(), help="who approves (default: current user)")
    approve_cmd.add_argument("--note", default="", help="reason or change ticket")

    drift = commands.add_parser(
        "drift", parents=[common, store], help="back up every device and report changes that were not approved"
    )
    drift.add_argument("--offline", action="store_true", help="use the vault only, do not connect to devices")
    drift.add_argument("--diff", action="store_true", help="also print what changed on each drifted device")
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


def cmd_backup(args: argparse.Namespace, devices: tuple[Device, ...]) -> int:
    results = fetch_all(devices, load_credentials(args.env_file), args.timeout)
    report = Vault(args.vault).save(results)

    for r in results:
        status = report.status_of(r.device)
        detail = f" - {r.error}" if status == "failed" else ""
        print(f"{r.device:<16} {status}{detail}")
    if report.commit:
        print(f"Saved as commit {report.commit[:7]} in {args.vault}")
    else:
        print("No configuration changed: nothing to commit.")
    return 0 if not report.failed else 1


def cmd_history(args: argparse.Namespace) -> int:
    for v in Vault(args.vault).history(args.name):
        print(f"{v.short}  {v.date}  {v.subject}")
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    diff = Vault(args.vault).diff(args.name, args.old, args.new)
    print(diff if diff else "No differences.", end="" if diff else "\n")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    print(Vault(args.vault).config_at(args.name, args.rev), end="")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    a = approve(Vault(args.vault), args.name, args.rev, args.by, args.note)
    print(f"{a.device}: version {a.short} approved by {a.by}")
    return 0


def cmd_drift(args: argparse.Namespace, devices: tuple[Device, ...]) -> int:
    vault = Vault(args.vault)
    failed: dict[str, str] = {}
    if not args.offline:
        # Read the devices first, so the check reflects what is running right now.
        report = vault.save(fetch_all(devices, load_credentials(args.env_file), args.timeout))
        failed = report.failed

    results = []
    print(f"{'DEVICE':<16} {'STATUS':<14} {'APPROVED':<9} {'CURRENT':<9} CHANGES")
    for device in devices:
        if device.name in failed:
            print(f"{device.name:<16} {'unreachable':<14} {'-':<9} {'-':<9} {failed[device.name]}")
            continue
        try:
            r = check_drift(vault, device.name)
        except VaultError:
            print(f"{device.name:<16} {'no backup':<14} {'-':<9} {'-':<9} run `configvault backup` first")
            failed[device.name] = "no backup"
            continue
        results.append(r)
        changes = f"+{r.added} -{r.removed}" if r.status == DRIFT else "-"
        status = r.status.upper() if r.status == DRIFT else r.status
        print(f"{r.device:<16} {status:<14} {r.approved or '-':<9} {r.current or '-':<9} {changes}")

    drifted = [r for r in results if r.status == DRIFT]
    if args.diff:
        for r in drifted:
            print(f"\n{r.diff}", end="")
    if drifted:
        print(f"\n{len(drifted)} device(s) changed without approval. Review with `configvault drift --diff`,")
        print("then approve the change (`configvault approve <device>`) or restore the approved configuration.")
    # Anything that is not compliant needs attention, so cron or CI can alert on it.
    return 0 if all(r.status == "compliant" for r in results) and not failed else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command in ("fetch", "backup", "drift"):
            devices = _select(load_inventory(args.inventory), args.device)
            handler = {"fetch": cmd_fetch, "backup": cmd_backup, "drift": cmd_drift}[args.command]
            return handler(args, devices)
        handlers = {"history": cmd_history, "diff": cmd_diff, "show": cmd_show, "approve": cmd_approve}
        return handlers[args.command](args)
    except (InventoryError, CredentialsError, VaultError, GitError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
