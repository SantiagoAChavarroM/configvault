"""SSH credentials from environment variables or a .env file.

Environment variables win, so Docker, cron or CI can set them without a file.
Credentials are never read from the inventory, which is meant to be shared.
"""

from __future__ import annotations

import os
from pathlib import Path

from .models import Credentials

USERNAME_VAR = "CONFIGVAULT_USERNAME"
PASSWORD_VAR = "CONFIGVAULT_PASSWORD"


class CredentialsError(ValueError):
    """Username or password is missing."""


def load_env_file(path: str | Path) -> dict[str, str]:
    """KEY=value lines; comments, blank lines and surrounding quotes are ignored."""
    path = Path(path)
    if not path.is_file():
        return {}
    values = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


def load_credentials(env_file: str | Path = ".env") -> Credentials:
    file_values = load_env_file(env_file)
    username = os.environ.get(USERNAME_VAR) or file_values.get(USERNAME_VAR, "")
    password = os.environ.get(PASSWORD_VAR) or file_values.get(PASSWORD_VAR, "")
    if not username or not password:
        raise CredentialsError(f"set {USERNAME_VAR} and {PASSWORD_VAR} in {env_file} or in the environment")
    return Credentials(username=username, password=password)
