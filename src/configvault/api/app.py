"""REST API and web dashboard: list devices, run backups, compare versions and report drift.

Read endpoints (GET) only look at the vault. Endpoints that connect to devices
or record approvals (POST) can be protected with a token: set
CONFIGVAULT_API_TOKEN and send it as `Authorization: Bearer <token>`.

The server listens on 127.0.0.1 by default, so it is not reachable from the network.
"""

from __future__ import annotations

import argparse
import os
import secrets
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import __version__
from ..collector import fetch_all
from ..credentials import CredentialsError, load_credentials, load_env_file
from ..inventory import InventoryError, load_inventory
from ..models import Device
from ..vault import GitError, Vault, VaultError, approve, check_drift, get_approval

TOKEN_VAR = "CONFIGVAULT_API_TOKEN"
LANG_VAR = "CONFIGVAULT_LANG"
LANGUAGES = ("en", "es")
STATIC_DIR = Path(__file__).parent / "static"


class ApproveRequest(BaseModel):
    rev: str = Field("HEAD", description="Version to approve; the latest by default")
    by: str = Field("api", description="Who approves the change")
    note: str = Field("", description="Reason or change ticket")


# ---------------------------------------------------------------- app factory


def create_app(
    inventory: str | Path = "inventory.yaml",
    vault_path: str | Path = "vault",
    env_file: str | Path = ".env",
    timeout: float = 15.0,
    fetcher=fetch_all,  # tests replace the SSH collector with a fake
    lang: str | None = None,
) -> FastAPI:
    app = FastAPI(
        title="ConfigVault",
        version=__version__,
        description="Network configuration backups with Git history and drift detection.",
    )
    vault = Vault(vault_path)
    # Two backups at the same time would race on the same Git working tree.
    write_lock = threading.Lock()
    env = load_env_file(env_file)
    token = os.environ.get(TOKEN_VAR) or env.get(TOKEN_VAR, "")
    # Dashboard language: argument, then environment, then .env, then English.
    lang = lang or os.environ.get(LANG_VAR) or env.get(LANG_VAR) or "en"
    if lang not in LANGUAGES:
        lang = "en"

    # ------------------------------------------------------------ helpers

    def devices() -> tuple[Device, ...]:
        try:
            return load_inventory(inventory)
        except InventoryError as exc:
            raise HTTPException(500, f"inventory: {exc}") from exc

    def device_or_404(name: str) -> Device:
        for d in devices():
            if d.name == name:
                return d
        raise HTTPException(404, f"device '{name}' is not in the inventory")

    def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
        if not token:
            return  # no token configured: local use only
        expected = f"Bearer {token}"
        if not authorization or not secrets.compare_digest(authorization, expected):
            raise HTTPException(401, "missing or invalid token", headers={"WWW-Authenticate": "Bearer"})

    def run_backup(selected: tuple[Device, ...]) -> dict:
        try:
            credentials = load_credentials(env_file)
        except CredentialsError as exc:
            raise HTTPException(500, str(exc)) from exc
        results = fetcher(selected, credentials, timeout)
        with write_lock:
            report = vault.save(results)
        return asdict(report)

    # ------------------------------------------------------------ page

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})

    # ------------------------------------------------------------ routes

    @app.get("/api/health", tags=["service"])
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/api/config", tags=["service"])
    def config_info():
        """Settings the dashboard needs: language, version and whether actions need a token."""
        return {"lang": lang, "version": __version__, "token_required": bool(token)}

    @app.get("/api/devices", tags=["devices"])
    def list_devices():
        """Inventory with the latest saved version and approval state of each device."""
        out = []
        for d in devices():
            try:
                latest = vault.history(d.name)[0]
                last = {"version": latest.short, "date": latest.date}
                status = check_drift(vault, d.name).status
            except VaultError:
                last, status = None, "no backup"
            approval = get_approval(vault, d.name)
            out.append(
                {
                    "name": d.name,
                    "host": d.host,
                    "port": d.port,
                    "device_type": d.device_type,
                    "last_backup": last,
                    "approved": approval.short if approval else None,
                    "status": status,
                }
            )
        return out

    @app.post("/api/backup", tags=["backups"], dependencies=[Depends(require_token)])
    def backup(device: Annotated[list[str] | None, Query(description="Only these devices (repeatable)")] = None):
        """Read the devices over SSH and commit the configurations that changed."""
        selected = devices() if not device else tuple(device_or_404(n) for n in device)
        return run_backup(selected)

    @app.get("/api/devices/{name}/history", tags=["devices"])
    def history(name: str):
        device_or_404(name)
        try:
            return [asdict(c) for c in vault.history(name)]
        except VaultError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/api/devices/{name}/config", tags=["devices"])
    def config(name: str, rev: str = "HEAD"):
        device_or_404(name)
        try:
            return {"device": name, "rev": rev, "config": vault.config_at(name, rev)}
        except VaultError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/api/devices/{name}/diff", tags=["devices"])
    def diff(name: str, old: str | None = None, new: str | None = None):
        """Unified diff between two versions; by default the last change."""
        device_or_404(name)
        try:
            text = vault.diff(name, old, new)
        except (VaultError, GitError) as exc:
            raise HTTPException(404, str(exc)) from exc
        return {"device": name, "old": old, "new": new, "changed": bool(text), "diff": text}

    @app.post("/api/devices/{name}/approve", tags=["drift"], dependencies=[Depends(require_token)])
    def approve_version(name: str, body: ApproveRequest):
        device_or_404(name)
        try:
            with write_lock:
                a = approve(vault, name, body.rev, body.by, body.note)
        except (VaultError, GitError) as exc:
            raise HTTPException(404, str(exc)) from exc
        return asdict(a)

    @app.get("/api/drift", tags=["drift"])
    def drift():
        """Compare the latest saved version of each device with its approved one (vault only)."""
        return _drift_report(vault, devices())

    @app.post("/api/drift", tags=["drift"], dependencies=[Depends(require_token)])
    def drift_now():
        """Back up every device first, then report drift on what is running right now."""
        report = run_backup(devices())
        return {**_drift_report(vault, devices()), "unreachable": report["failed"]}

    return app


def _drift_report(vault: Vault, devices: tuple[Device, ...]) -> dict:
    results = []
    for d in devices:
        try:
            results.append(asdict(check_drift(vault, d.name)))
        except VaultError:
            results.append({"device": d.name, "status": "no backup"})
    drifted = [r["device"] for r in results if r["status"] == "drift"]
    return {"compliant": all(r["status"] == "compliant" for r in results), "drifted": drifted, "devices": results}


# ---------------------------------------------------------------- entry point


def main(argv: list[str] | None = None) -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="configvault-api", description="Serve the ConfigVault REST API.")
    parser.add_argument("-i", "--inventory", default="inventory.yaml")
    parser.add_argument("--vault", default="vault")
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (default: 127.0.0.1, local only)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--lang", choices=LANGUAGES, help=f"dashboard language (default: {LANG_VAR} or en)")
    args = parser.parse_args(argv)
    app = create_app(args.inventory, args.vault, args.env_file, lang=args.lang)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
