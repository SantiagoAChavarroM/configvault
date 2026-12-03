"""Approved configurations and drift detection.

An approved configuration is the version of a device that someone reviewed
and accepted. It is kept as an annotated Git tag, approved/<device>, so the
vault itself records who approved what and when.

Drift is any difference between the approved version and the current one:
a change that nobody approved.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass

from .store import Vault, VaultError

TAG_PREFIX = "approved/"

# Result of a drift check for one device.
COMPLIANT = "compliant"  # current configuration is the approved one
DRIFT = "drift"  # it changed after the approval
UNAPPROVED = "not approved"  # nobody approved a version yet


@dataclass(frozen=True)
class Approval:
    device: str
    sha: str
    date: str
    by: str
    note: str

    @property
    def short(self) -> str:
        return self.sha[:7]


@dataclass
class DriftResult:
    device: str
    status: str
    approved: str | None = None  # short sha of the approved version
    current: str | None = None  # short sha of the latest version
    added: int = 0  # lines added since the approval
    removed: int = 0  # lines removed since the approval
    diff: str = ""


def approve(vault: Vault, device: str, rev: str = "HEAD", by: str = "unknown", note: str = "") -> Approval:
    """Mark a version of a device as approved (the latest one by default)."""
    vault.config_at(device, rev)  # fails clearly if the device has no such version
    # Tag the commit where this configuration was saved, not a later backup that left
    # the device unchanged: approved and current versions then compare by sha.
    version = vault.repo.log(vault.relpath(device), rev)[0].sha
    message = f"Approved by {by}" + (f"\n\n{note.strip()}" if note.strip() else "")
    vault.repo.tag(TAG_PREFIX + device, version, message)
    approval = get_approval(vault, device)
    if approval is None:
        raise VaultError(f"could not read the approval of '{device}' after creating it")
    return approval


def get_approval(vault: Vault, device: str) -> Approval | None:
    info = vault.repo.tag_info(TAG_PREFIX + device)
    if info is None:
        return None
    sha, date, message = info
    subject, _, note = message.partition("\n\n")
    by = subject.removeprefix("Approved by ").strip() or "unknown"
    return Approval(device=device, sha=sha, date=date, by=by, note=note.strip())


def check_drift(vault: Vault, device: str) -> DriftResult:
    """Compare the latest saved configuration of a device with its approved version."""
    latest = vault.history(device)[0]
    approval = get_approval(vault, device)
    if approval is None:
        return DriftResult(device=device, status=UNAPPROVED, current=latest.short)

    before = vault.config_at(device, approval.sha)
    after = vault.config_at(device, latest.sha)
    if before == after:
        return DriftResult(device=device, status=COMPLIANT, approved=approval.short, current=latest.short)

    diff_lines = list(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            f"{device} approved @ {approval.short}",
            f"{device} current @ {latest.short}",
        )
    )
    # Count content lines only, not the ---/+++ headers.
    added = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))
    return DriftResult(
        device=device,
        status=DRIFT,
        approved=approval.short,
        current=latest.short,
        added=added,
        removed=removed,
        diff="".join(diff_lines),
    )
