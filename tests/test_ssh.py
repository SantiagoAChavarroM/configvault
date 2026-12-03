from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException

from configvault.collector import fetch_all, fetch_config
from configvault.models import Device
from conftest import FakeSession

R1 = Device(name="r1", host="127.0.0.1", port=2201)


def connector(**fake):
    sessions = []

    def connect(**params):
        session = FakeSession(**fake, **params)
        sessions.append(session)
        return session

    connect.sessions = sessions
    return connect


def test_fetch_returns_clean_config_and_uses_device_settings(creds):
    connect = connector()
    result = fetch_config(R1, creds, timeout=5, connect=connect)
    assert result.ok and result.config.startswith("!\nfrr version")
    params = connect.sessions[0].params
    assert (params["host"], params["port"], params["device_type"]) == ("127.0.0.1", 2201, "cisco_ios")
    assert params["username"] == "netops" and params["conn_timeout"] == 5
    assert connect.sessions[0].commands == ["show running-config"]


def test_authentication_error_is_explained(creds):
    result = fetch_config(R1, creds, connect=connector(error=NetmikoAuthenticationException("bad")))
    assert not result.ok and "authentication failed" in result.error


def test_timeout_names_the_address(creds):
    result = fetch_config(R1, creds, connect=connector(error=NetmikoTimeoutException("slow")))
    assert result.error == "no SSH answer from 127.0.0.1:2201"


def test_empty_configuration_is_a_failure(creds):
    result = fetch_config(R1, creds, connect=connector(output="Building configuration...\n"))
    assert not result.ok and "empty" in result.error


def test_fetch_all_keeps_inventory_order(creds):
    devices = tuple(Device(name=f"r{i}", host="127.0.0.1", port=2200 + i) for i in (3, 1, 2))
    results = fetch_all(devices, creds, connect=connector())
    assert [r.device for r in results] == ["r3", "r1", "r2"]


def test_password_is_hidden_in_repr(creds):
    assert "secret" not in repr(creds)
