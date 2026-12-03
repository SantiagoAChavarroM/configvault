import pytest

from configvault.credentials import PASSWORD_VAR, CredentialsError, load_credentials


def test_from_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# lab\nCONFIGVAULT_USERNAME=netops\nCONFIGVAULT_PASSWORD='s3cret'\n")
    creds = load_credentials(env)
    assert (creds.username, creds.password) == ("netops", "s3cret")


def test_environment_wins_over_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("CONFIGVAULT_USERNAME=netops\nCONFIGVAULT_PASSWORD=old\n")
    monkeypatch.setenv(PASSWORD_VAR, "new")
    assert load_credentials(env).password == "new"


def test_missing_credentials(tmp_path):
    with pytest.raises(CredentialsError, match="CONFIGVAULT_USERNAME"):
        load_credentials(tmp_path / "missing.env")
