import subprocess

import pytest

from configvault.models import FetchResult
from configvault.vault import GitError, Vault, VaultError
from configvault.vault.repo import GitRepo

R1_V1 = "hostname r1\nrouter ospf\n network 10.0.12.0/24 area 0\nend\n"
R1_V2 = "hostname r1\nrouter ospf\n network 10.0.12.0/24 area 0\n network 10.0.99.0/24 area 0\nend\n"
R2 = "hostname r2\nend\n"


def ok(name, config):
    return FetchResult(device=name, ok=True, config=config)


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path / "vault")


def test_first_backup_adds_every_device(vault):
    report = vault.save([ok("r1", R1_V1), ok("r2", R2)])
    assert report.added == ["r1", "r2"] and report.commit
    assert vault.devices() == ["r1", "r2"]
    assert (vault.path / "configs" / "r1.cfg").read_text() == R1_V1


def test_no_commit_when_nothing_changed(vault):
    vault.save([ok("r1", R1_V1)])
    report = vault.save([ok("r1", R1_V1)])
    assert report.commit is None and report.unchanged == ["r1"]
    assert len(vault.history("r1")) == 1


def test_change_creates_a_version_with_a_readable_message(vault):
    vault.save([ok("r1", R1_V1), ok("r2", R2)])
    report = vault.save([ok("r1", R1_V2), ok("r2", R2), FetchResult(device="r3", ok=False, error="no SSH answer")])
    assert report.changed == ["r1"] and report.unchanged == ["r2"] and report.failed == {"r3": "no SSH answer"}

    message = subprocess.run(
        ["git", "-C", str(vault.path), "log", "-1", "--format=%B"], capture_output=True, text=True
    ).stdout
    assert message.startswith("Backup - changed: r1\n")
    assert "r2: unchanged" in message and "r3: FAILED - no SSH answer" in message


def test_failed_device_keeps_its_last_good_config(vault):
    vault.save([ok("r1", R1_V1)])
    vault.save([FetchResult(device="r1", ok=False, error="timeout")])
    assert vault.config_at("r1") == R1_V1


def test_history_diff_and_show(vault):
    first = vault.save([ok("r1", R1_V1)]).commit
    vault.save([ok("r1", R1_V2)])

    history = vault.history("r1")
    assert len(history) == 2 and history[1].sha == first

    diff = vault.diff("r1")  # default: the last change
    assert "+ network 10.0.99.0/24 area 0" in diff
    assert diff.startswith(f"--- r1 @ {first[:7]}")

    assert vault.config_at("r1", first[:7]) == R1_V1
    assert vault.config_at("r1", "HEAD") == R1_V2
    assert vault.diff("r1", "HEAD", "HEAD") == ""


def test_errors_are_explained(vault):
    with pytest.raises(VaultError, match="no backups of 'r1'"):
        vault.history("r1")  # empty vault
    vault.save([ok("r1", R1_V1)])
    with pytest.raises(VaultError, match="only one version"):
        vault.diff("r1")
    with pytest.raises(VaultError, match="unknown revision"):
        vault.config_at("r1", "deadbeef")


def test_commits_ignore_the_users_git_identity(vault, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Someone Else")
    vault.save([ok("r1", R1_V1)])
    author = subprocess.run(
        ["git", "-C", str(vault.path), "log", "-1", "--format=%an <%ae>"], capture_output=True, text=True
    ).stdout.strip()
    assert author == "ConfigVault <configvault@localhost>"


def test_git_errors_carry_the_reason(tmp_path):
    with pytest.raises(GitError, match="git show failed"):
        GitRepo(tmp_path)._git("show", "nothing")
