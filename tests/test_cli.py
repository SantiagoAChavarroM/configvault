import pytest

from configvault import __version__, cli
from configvault.models import FetchResult

INVENTORY = "devices:\n  - name: r1\n    host: 127.0.0.1\n  - name: r2\n    host: 127.0.0.1\n"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    (tmp_path / "inventory.yaml").write_text(INVENTORY)
    (tmp_path / ".env").write_text("CONFIGVAULT_USERNAME=netops\nCONFIGVAULT_PASSWORD=x\n")

    def fake_fetch_all(devices, credentials, timeout):
        return [
            FetchResult(device=d.name, ok=d.name != "r2", config="hostname x\n", error="no SSH answer") for d in devices
        ]

    monkeypatch.setattr(cli, "fetch_all", fake_fetch_all)
    return tmp_path


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_fetch_saves_files_and_reports_failures(setup, capsys):
    assert cli.main(["fetch", "-o", "out"]) == 1  # r2 failed
    assert (setup / "out" / "r1.cfg").read_text() == "hostname x\n"
    assert not (setup / "out" / "r2.cfg").exists()
    assert "r2: FAILED - no SSH answer" in capsys.readouterr().err


def test_fetch_one_device_prints_it(setup, capsys):
    assert cli.main(["fetch", "-d", "r1"]) == 0
    assert "===== r1 =====" in capsys.readouterr().out


def test_unknown_device_and_missing_inventory(setup, capsys):
    assert cli.main(["fetch", "-d", "r9"]) == 2
    assert cli.main(["fetch", "-i", "nope.yaml"]) == 2
    assert "Not in the inventory: r9" in capsys.readouterr().err


def test_backup_history_diff_and_show(setup, monkeypatch, capsys):
    configs = iter(["hostname r1\nend\n", "hostname r1-new\nend\n"])

    def fetch_one_device(devices, credentials, timeout):
        return [FetchResult(device="r1", ok=True, config=next(configs))]

    monkeypatch.setattr(cli, "fetch_all", fetch_one_device)
    assert cli.main(["backup", "-d", "r1"]) == 0
    assert cli.main(["backup", "-d", "r1"]) == 0
    out = capsys.readouterr().out
    assert "r1               added" in out and "r1               changed" in out

    assert cli.main(["history", "r1"]) == 0
    assert capsys.readouterr().out.count("Backup - ") == 2

    assert cli.main(["diff", "r1"]) == 0
    assert "+hostname r1-new" in capsys.readouterr().out

    assert cli.main(["show", "r1", "HEAD~1"]) == 0
    assert capsys.readouterr().out == "hostname r1\nend\n"


def test_vault_errors_exit_with_2(setup, capsys):
    assert cli.main(["history", "r1"]) == 2
    assert "no backups of 'r1'" in capsys.readouterr().err


def test_approve_and_drift(setup, monkeypatch, capsys):
    configs = iter(["hostname r1\nend\n", "hostname r1\nend\n", "hostname hacked\nend\n"])

    def fetch_one_device(devices, credentials, timeout):
        return [FetchResult(device="r1", ok=True, config=next(configs))]

    monkeypatch.setattr(cli, "fetch_all", fetch_one_device)
    cli.main(["backup", "-d", "r1"])
    assert cli.main(["approve", "r1", "--by", "santiago"]) == 0
    assert "approved by santiago" in capsys.readouterr().out

    assert cli.main(["drift", "-d", "r1"]) == 0  # same configuration
    assert "compliant" in capsys.readouterr().out

    assert cli.main(["drift", "-d", "r1", "--diff"]) == 1  # changed without approval
    out = capsys.readouterr().out
    assert "DRIFT" in out and "+hostname hacked" in out

    assert cli.main(["drift", "-d", "r1", "--offline"]) == 1  # vault only, no SSH
