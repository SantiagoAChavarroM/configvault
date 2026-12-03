"""Collect running configurations from many devices at once."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..models import Credentials, Device, FetchResult
from .cleanup import clean_config
from .ssh import Connector, fetch_config

__all__ = ["clean_config", "fetch_all", "fetch_config"]


def fetch_all(
    devices: tuple[Device, ...],
    credentials: Credentials,
    timeout: float = 15.0,
    max_workers: int = 8,
    connect: Connector | None = None,
) -> list[FetchResult]:
    """SSH sessions run in parallel; results keep the inventory order."""
    extra = {"connect": connect} if connect else {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(lambda d: fetch_config(d, credentials, timeout, **extra), devices))
