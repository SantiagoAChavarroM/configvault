"""Types shared by the inventory, the collector and the vault."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Device:
    name: str
    host: str
    port: int = 22
    device_type: str = "cisco_ios"  # Netmiko driver; FRR's vtysh behaves like Cisco IOS


@dataclass(frozen=True)
class Credentials:
    username: str
    password: str

    def __repr__(self) -> str:
        # Keep the password out of logs, tracebacks and test output.
        return f"Credentials(username={self.username!r}, password='***')"


@dataclass
class FetchResult:
    device: str
    ok: bool
    config: str = ""  # cleaned running configuration
    error: str | None = None
    duration_s: float | None = None
