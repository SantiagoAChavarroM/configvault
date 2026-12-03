"""Normalize a running configuration before it is stored.

Some lines change on every read even when nothing was configured (banners,
timestamps, counters). Removing them means a new version in the vault always
reflects a real configuration change.
"""

from __future__ import annotations

import re

# Lines that carry no configuration, seen on FRR and Cisco IOS.
_VOLATILE = [
    re.compile(r"^Building configuration\.\.\.$"),
    re.compile(r"^Current configuration\s*:.*$"),  # IOS adds the size in bytes
    re.compile(r"^! Last configuration change at .*$"),
    re.compile(r"^! NVRAM config last updated at .*$"),
    re.compile(r"^! No configuration change since last restart$"),
    re.compile(r"^ntp clock-period \d+$"),  # adjusted by the device itself
]


def clean_config(raw: str) -> str:
    lines = []
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = line.rstrip()
        if any(pattern.match(line) for pattern in _VOLATILE):
            continue
        lines.append(line)

    # Drop blank lines left at the start and end, keep the ones inside.
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines) + "\n" if lines else ""
