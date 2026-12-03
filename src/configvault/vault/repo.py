"""Minimal wrapper around the `git` command for the configuration vault.

Plain `git` is used instead of a library: it is installed everywhere ConfigVault
runs, and every command here is one a network engineer can repeat by hand.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Commits in the vault are made by the tool, not by the person running it,
# and must not depend on that person's git settings (identity, signing, hooks).
_IDENTITY = {
    "GIT_AUTHOR_NAME": "ConfigVault",
    "GIT_AUTHOR_EMAIL": "configvault@localhost",
    "GIT_COMMITTER_NAME": "ConfigVault",
    "GIT_COMMITTER_EMAIL": "configvault@localhost",
    "GIT_TERMINAL_PROMPT": "0",
}
_SAFE_CONFIG = ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]

# Field separator for `git log` output: a control character never found in messages.
_SEP = "\x1f"


class GitError(RuntimeError):
    """A git command failed."""


@dataclass(frozen=True)
class Commit:
    sha: str
    short: str
    date: str  # ISO 8601 with offset
    subject: str


class GitRepo:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        proc = subprocess.run(
            ["git", *_SAFE_CONFIG, "-C", str(self.path), *args],
            capture_output=True,
            text=True,
            env={**os.environ, **_IDENTITY},
        )
        if check and proc.returncode != 0:
            raise GitError(f"git {args[0]} failed: {proc.stderr.strip() or proc.stdout.strip()}")
        return proc

    @property
    def exists(self) -> bool:
        return (self.path / ".git").is_dir()

    def init(self) -> None:
        """Create the repository if needed, with `main` as its branch."""
        if self.exists:
            return
        self.path.mkdir(parents=True, exist_ok=True)
        self._git("init", "-q")
        self._git("symbolic-ref", "HEAD", "refs/heads/main")  # also works on git < 2.28

    def commit_all(self, message: str) -> str | None:
        """Commit every change in the working tree. Returns the new sha, or None if nothing changed."""
        self._git("add", "-A")
        if self._git("diff", "--cached", "--quiet", check=False).returncode == 0:
            return None
        self._git("commit", "-q", "-m", message)
        return self._git("rev-parse", "HEAD").stdout.strip()

    def log(self, path: str, rev: str = "HEAD") -> list[Commit]:
        """Commits up to `rev` that touched `path`, newest first."""
        if not self.exists or self._git("rev-parse", "--verify", "-q", "HEAD", check=False).returncode != 0:
            return []
        fmt = _SEP.join(["%H", "%h", "%aI", "%s"])
        out = self._git("log", f"--format={fmt}", self.resolve(rev), "--", path).stdout
        return [Commit(*line.split(_SEP, 3)) for line in out.splitlines() if line]

    def show(self, rev: str, path: str) -> str:
        """Content of `path` at revision `rev`."""
        return self._git("show", f"{rev}:{path}").stdout

    def resolve(self, rev: str) -> str:
        """Full sha of a revision (short sha, HEAD~1, tag...)."""
        proc = self._git("rev-parse", "--verify", "-q", f"{rev}^{{commit}}", check=False)
        if proc.returncode != 0:
            raise GitError(f"unknown revision: {rev}")
        return proc.stdout.strip()

    # ------------------------------------------------------------ tags

    def tag(self, name: str, rev: str, message: str) -> None:
        """Create or move an annotated tag (it records who, when and why)."""
        self._git("tag", "-a", "-f", "-m", message, name, self.resolve(rev))

    def tag_info(self, name: str) -> tuple[str, str, str] | None:
        """(commit sha, date, message) of an annotated tag, or None if it does not exist."""
        if not self.exists:
            return None
        fmt = _SEP.join(["%(*objectname)", "%(taggerdate:iso-strict)", "%(contents)"])
        out = self._git("for-each-ref", f"--format={fmt}", f"refs/tags/{name}").stdout
        if not out.strip():
            return None
        sha, date, message = out.split(_SEP, 2)
        return sha, date, message.strip()
