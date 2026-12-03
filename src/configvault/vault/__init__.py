"""Configuration history kept in a Git repository."""

from .drift import COMPLIANT, DRIFT, UNAPPROVED, Approval, DriftResult, approve, check_drift, get_approval
from .repo import Commit, GitError
from .store import BackupReport, Vault, VaultError

__all__ = [
    "COMPLIANT",
    "DRIFT",
    "UNAPPROVED",
    "Approval",
    "BackupReport",
    "Commit",
    "DriftResult",
    "GitError",
    "Vault",
    "VaultError",
    "approve",
    "check_drift",
    "get_approval",
]
