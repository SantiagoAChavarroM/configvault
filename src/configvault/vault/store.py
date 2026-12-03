"""The configuration vault: one file per device, one Git commit per backup.

    vault/
    ├── .git/
    └── configs/
        ├── r1.cfg
        └── r2.cfg

A backup only creates a commit when a configuration really changed, so the
history of a device is the list of its changes.
"""

from __future__ import annotations

import difflib
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..models import FetchResult
from .repo import Commit, GitError, GitRepo

CONFIG_DIR = "configs"


class VaultError(RuntimeError):
    """The requested device or version is not in the vault."""


@dataclass
class BackupReport:
    at: str
    commit: str | None = None  # None when nothing changed
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)

    def status_of(self, device: str) -> str:
        for status in ("added", "changed", "unchanged"):
            if device in getattr(self, status):
                return status
        return "failed"


class Vault:
    def __init__(self, path: str | Path = "vault"):
        self.path = Path(path)
        self.repo = GitRepo(self.path)

    def _relpath(self, device: str) -> str:
        return f"{CONFIG_DIR}/{device}.cfg"

    # ------------------------------------------------------------ writing

    def save(self, results: list[FetchResult]) -> BackupReport:
        """Store the configurations that were read and commit the ones that changed."""
        self.repo.init()
        report = BackupReport(at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))

        for r in results:
            if not r.ok:
                report.failed[r.device] = r.error or "unknown error"
                continue
            file = self.path / self._relpath(r.device)
            previous = file.read_text(encoding="utf-8") if file.exists() else None
            if previous == r.config:
                report.unchanged.append(r.device)
                continue
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(r.config, encoding="utf-8")
            (report.added if previous is None else report.changed).append(r.device)

        if report.added or report.changed:
            report.commit = self.repo.commit_all(_commit_message(report))
        return report

    # ------------------------------------------------------------ reading

    def devices(self) -> list[str]:
        folder = self.path / CONFIG_DIR
        return sorted(p.stem for p in folder.glob("*.cfg")) if folder.is_dir() else []

    def history(self, device: str) -> list[Commit]:
        """Versions of a device, newest first."""
        versions = self.repo.log(self._relpath(device))
        if not versions:
            raise VaultError(f"no backups of '{device}' in {self.path}")
        return versions

    def config_at(self, device: str, rev: str = "HEAD") -> str:
        try:
            return self.repo.show(self.repo.resolve(rev), self._relpath(device))
        except GitError as exc:
            raise VaultError(f"'{device}' has no version at {rev}: {exc}") from exc

    def diff(self, device: str, old: str | None = None, new: str | None = None) -> str:
        """Unified diff between two versions; by default the last change of the device."""
        versions = self.history(device)
        if old is None:
            if len(versions) < 2:
                raise VaultError(f"'{device}' has only one version: nothing to compare yet")
            old = versions[1].short
        new = new or versions[0].short
        before = self.config_at(device, old).splitlines(keepends=True)
        after = self.config_at(device, new).splitlines(keepends=True)
        return "".join(difflib.unified_diff(before, after, f"{device} @ {old}", f"{device} @ {new}"))


def _commit_message(report: BackupReport) -> str:
    """Subject names what changed; the body lists every device of the run."""
    parts = []
    if report.changed:
        parts.append(f"changed: {', '.join(report.changed)}")
    if report.added:
        parts.append(f"added: {', '.join(report.added)}")
    lines = [f"Backup - {'; '.join(parts)}", "", f"Taken at {report.at}", ""]
    for name in sorted([*report.added, *report.changed, *report.unchanged]):
        lines.append(f"{name}: {report.status_of(name)}")
    for name, error in sorted(report.failed.items()):
        lines.append(f"{name}: FAILED - {error}")
    return "\n".join(lines)
