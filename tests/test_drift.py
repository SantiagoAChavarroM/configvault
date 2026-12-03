import pytest

from configvault.models import FetchResult
from configvault.vault import COMPLIANT, DRIFT, UNAPPROVED, Vault, VaultError, approve, check_drift, get_approval

V1 = "hostname r1\nrouter ospf\n network 10.0.12.0/24 area 0\nend\n"
V2 = "hostname r1\nrouter ospf\n network 10.0.99.0/24 area 0\nend\n"


def ok(name, config):
    return FetchResult(device=name, ok=True, config=config)


@pytest.fixture
def vault(tmp_path):
    v = Vault(tmp_path / "vault")
    v.save([ok("r1", V1), ok("r2", "hostname r2\n")])
    return v


def test_device_without_approval(vault):
    assert check_drift(vault, "r1").status == UNAPPROVED


def test_approval_records_who_and_why(vault):
    a = approve(vault, "r1", by="santiago", note="CHG-1042")
    assert (a.by, a.note) == ("santiago", "CHG-1042")
    assert get_approval(vault, "r1") == a


def test_unapproved_change_is_drift(vault):
    approve(vault, "r1", by="santiago")
    vault.save([ok("r1", V2), ok("r2", "hostname r2\n")])
    r = check_drift(vault, "r1")
    assert r.status == DRIFT and (r.added, r.removed) == (1, 1)
    assert "+ network 10.0.99.0/24 area 0" in r.diff and "- network 10.0.12.0/24 area 0" in r.diff
    assert check_drift(vault, "r2").status == UNAPPROVED


def test_approving_the_change_clears_the_drift(vault):
    approve(vault, "r1")
    vault.save([ok("r1", V2)])
    approve(vault, "r1", note="reviewed")
    assert check_drift(vault, "r1").status == COMPLIANT


def test_restoring_the_approved_config_clears_the_drift(vault):
    approve(vault, "r1")
    vault.save([ok("r1", V2)])
    vault.save([ok("r1", V1)])  # someone rolled the change back
    assert check_drift(vault, "r1").status == COMPLIANT


def test_approval_points_to_the_devices_own_version(vault):
    first = vault.history("r1")[0].sha
    vault.save([ok("r1", V1), ok("r2", "hostname r2-new\n")])  # new commit, r1 unchanged
    assert approve(vault, "r1").sha == first


def test_unknown_version_cannot_be_approved(vault):
    with pytest.raises(VaultError):
        approve(vault, "r1", "deadbeef")
