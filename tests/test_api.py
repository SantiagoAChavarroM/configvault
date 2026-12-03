import pytest
from fastapi.testclient import TestClient

from configvault.api import create_app
from configvault.api.app import TOKEN_VAR
from configvault.models import FetchResult

INVENTORY = "devices:\n  - name: r1\n    host: 127.0.0.1\n  - name: r2\n    host: 127.0.0.1\n"


class FakeFetcher:
    """Returns the next prepared configuration of each device on every backup."""

    def __init__(self):
        self.configs = {"r1": ["hostname r1\nend\n"], "r2": ["hostname r2\nend\n"]}

    def __call__(self, devices, credentials, timeout):
        out = []
        for d in devices:
            queue = self.configs[d.name]
            config = queue.pop(0) if len(queue) > 1 else queue[0]
            out.append(FetchResult(device=d.name, ok=True, config=config))
        return out


@pytest.fixture
def fetcher():
    return FakeFetcher()


@pytest.fixture
def make_client(tmp_path, fetcher, monkeypatch):
    (tmp_path / "inventory.yaml").write_text(INVENTORY)
    (tmp_path / ".env").write_text("CONFIGVAULT_USERNAME=netops\nCONFIGVAULT_PASSWORD=x\n")
    monkeypatch.delenv(TOKEN_VAR, raising=False)
    monkeypatch.delenv("CONFIGVAULT_LANG", raising=False)

    def make(token=None):
        if token:
            monkeypatch.setenv(TOKEN_VAR, token)
        return TestClient(create_app("inventory.yaml", "vault", ".env", fetcher=fetcher))

    return make


def test_devices_before_and_after_a_backup(make_client):
    client = make_client()
    assert [d["status"] for d in client.get("/api/devices").json()] == ["no backup", "no backup"]

    report = client.post("/api/backup").json()
    assert report["added"] == ["r1", "r2"] and report["commit"]

    devices = client.get("/api/devices").json()
    assert devices[0]["last_backup"]["version"] and devices[0]["status"] == "not approved"


def test_backup_of_one_device(make_client):
    client = make_client()
    assert client.post("/api/backup", params={"device": "r2"}).json()["added"] == ["r2"]
    assert client.post("/api/backup", params={"device": "r9"}).status_code == 404


def test_history_config_and_diff(make_client, fetcher):
    client = make_client()
    fetcher.configs["r1"] = ["hostname r1\nend\n", "hostname core-r1\nend\n"]
    client.post("/api/backup")
    client.post("/api/backup")

    history = client.get("/api/devices/r1/history").json()
    assert len(history) == 2
    old = client.get("/api/devices/r1/config", params={"rev": history[1]["short"]}).json()
    assert old["config"] == "hostname r1\nend\n"

    diff = client.get("/api/devices/r1/diff").json()
    assert diff["changed"] and "+hostname core-r1" in diff["diff"]


def test_approve_and_drift(make_client, fetcher):
    client = make_client()
    client.post("/api/backup")
    for name in ("r1", "r2"):
        approval = client.post(f"/api/devices/{name}/approve", json={"by": "santiago", "note": "baseline"}).json()
        assert approval["by"] == "santiago"
    assert client.get("/api/drift").json()["compliant"] is True

    fetcher.configs["r2"] = ["hostname r2-hacked\nend\n"]
    report = client.post("/api/drift").json()  # backs up first, then compares
    assert report["compliant"] is False and report["drifted"] == ["r2"]
    r2 = next(d for d in report["devices"] if d["device"] == "r2")
    assert (r2["added"], r2["removed"]) == (1, 1)


def test_unknown_device_and_missing_versions(make_client):
    client = make_client()
    assert client.get("/api/devices/r9/history").status_code == 404
    assert client.get("/api/devices/r1/history").status_code == 404  # no backup yet
    client.post("/api/backup")
    assert client.get("/api/devices/r1/diff").status_code == 404  # only one version
    assert client.post("/api/devices/r1/approve", json={"rev": "deadbeef"}).status_code == 404


def test_token_protects_actions_but_not_reads(make_client):
    client = make_client(token="s3cret")
    assert client.post("/api/backup").status_code == 401
    assert client.post("/api/backup", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/api/backup", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert client.get("/api/devices").status_code == 200


def test_health_and_docs(make_client):
    client = make_client()
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/docs").status_code == 200


def test_dashboard_page_is_served(make_client):
    page = make_client().get("/")
    assert page.status_code == 200
    assert "<title>ConfigVault</title>" in page.text
    assert "/api/drift" in page.text  # the page reads the same API


def test_config_reports_language_and_token(make_client, monkeypatch):
    assert make_client().get("/api/config").json()["token_required"] is False
    assert make_client(token="s3cret").get("/api/config").json()["token_required"] is True

    monkeypatch.setenv("CONFIGVAULT_LANG", "es")
    assert make_client().get("/api/config").json()["lang"] == "es"
    monkeypatch.setenv("CONFIGVAULT_LANG", "fr")  # unsupported: falls back to English
    assert make_client().get("/api/config").json()["lang"] == "en"
