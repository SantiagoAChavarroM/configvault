"""Read the running configuration of a device over SSH with Netmiko."""

from __future__ import annotations

import time
from collections.abc import Callable

from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException

from ..models import Credentials, Device, FetchResult
from .cleanup import clean_config

SHOW_RUNNING = "show running-config"

# Tests pass a fake here instead of opening real SSH sessions.
Connector = Callable[..., object]


def fetch_config(
    device: Device,
    credentials: Credentials,
    timeout: float = 15.0,
    connect: Connector = ConnectHandler,
) -> FetchResult:
    start = time.perf_counter()
    try:
        with connect(
            device_type=device.device_type,
            host=device.host,
            port=device.port,
            username=credentials.username,
            password=credentials.password,
            conn_timeout=timeout,
            auth_timeout=timeout,
            banner_timeout=timeout,
        ) as session:
            raw = session.send_command(SHOW_RUNNING, read_timeout=timeout)

    # Short, readable reasons: the full tracebacks add nothing for an operator.
    except NetmikoAuthenticationException:
        return _failed(device, "authentication failed (check username and password)", start)
    except NetmikoTimeoutException:
        return _failed(device, f"no SSH answer from {device.host}:{device.port}", start)
    except (OSError, ValueError) as exc:
        return _failed(device, f"connection error: {exc}", start)

    config = clean_config(raw)
    if not config:
        return _failed(device, "the device returned an empty configuration", start)
    return FetchResult(device=device.name, ok=True, config=config, duration_s=_elapsed(start))


def _elapsed(start: float) -> float:
    return round(time.perf_counter() - start, 2)


def _failed(device: Device, error: str, start: float) -> FetchResult:
    return FetchResult(device=device.name, ok=False, error=error, duration_s=_elapsed(start))
