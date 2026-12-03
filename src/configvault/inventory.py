"""Load and validate the YAML device inventory.

defaults:
  device_type: cisco_ios
  port: 22
devices:
  - name: r1
    host: 127.0.0.1
    port: 2201
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from .models import Device

# Device names become file names in the vault, so keep them simple.
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class InventoryError(ValueError):
    """The inventory file is missing or invalid."""


def _parse_port(raw: object, where: str) -> int:
    # bool is a subclass of int in Python, so `true` would pass as port 1.
    if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= 65535:
        raise InventoryError(f"{where}: port must be a number between 1 and 65535")
    return raw


def parse_inventory(data: object) -> tuple[Device, ...]:
    if not isinstance(data, dict):
        raise InventoryError("Inventory must be a mapping with a 'devices' list")

    defaults = data.get("defaults") or {}
    if not isinstance(defaults, dict):
        raise InventoryError("'defaults' must be a mapping")
    default_port = _parse_port(defaults.get("port", 22), "defaults")
    default_type = str(defaults.get("device_type", "cisco_ios"))

    raw_devices = data.get("devices")
    if not isinstance(raw_devices, list) or not raw_devices:
        raise InventoryError("Inventory needs a non-empty 'devices' list")

    devices = []
    for index, raw in enumerate(raw_devices, start=1):
        if not isinstance(raw, dict):
            raise InventoryError(f"Device #{index} must be a mapping with 'name' and 'host'")
        name, host = raw.get("name"), raw.get("host")
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise InventoryError(f"Device #{index}: 'name' must use letters, digits, '.', '_' or '-'")
        if not isinstance(host, str) or not host.strip():
            raise InventoryError(f"Device '{name}' is missing a 'host'")
        devices.append(
            Device(
                name=name,
                host=host.strip(),
                port=_parse_port(raw.get("port", default_port), f"Device '{name}'"),
                device_type=str(raw.get("device_type", default_type)),
            )
        )

    # Names identify files and history entries, so they must be unique.
    names = [d.name for d in devices]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise InventoryError(f"Duplicate device names: {', '.join(duplicates)}")
    return tuple(devices)


def load_inventory(path: str | Path) -> tuple[Device, ...]:
    path = Path(path)
    if not path.is_file():
        raise InventoryError(f"Inventory file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))  # safe_load never runs YAML tags
    except yaml.YAMLError as exc:
        raise InventoryError(f"Invalid YAML in {path}: {exc}") from exc
    return parse_inventory(data)
