"""Shared helpers: tests never open real SSH sessions."""

from __future__ import annotations

import pytest

from configvault.credentials import PASSWORD_VAR, USERNAME_VAR
from configvault.models import Credentials

# `show running-config` exactly as an FRR router in the lab prints it.
FRR_RUNNING = """Building configuration...

Current configuration:
!
frr version 10.2.1_git
frr defaults traditional
hostname r1
!
router ospf
 ospf router-id 1.1.1.1
 network 10.0.12.0/24 area 0
exit
!
end
"""


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    # Default paths stay out of the project and real credentials do not leak in.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(USERNAME_VAR, raising=False)
    monkeypatch.delenv(PASSWORD_VAR, raising=False)


@pytest.fixture
def creds():
    return Credentials(username="netops", password="secret")


class FakeSession:
    """Stands in for a Netmiko connection."""

    def __init__(self, output=FRR_RUNNING, error=None, **params):
        self.output, self.error, self.params, self.commands = output, error, params, []

    def __enter__(self):
        if self.error:
            raise self.error
        return self

    def __exit__(self, *exc):
        return False

    def send_command(self, command, **kwargs):
        self.commands.append(command)
        return self.output
