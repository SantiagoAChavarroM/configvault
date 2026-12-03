# ConfigVault

**Author:** Santiago Alejandro Chavarro Murillo  
**GitHub:** [SantiagoAChavarroM](https://github.com/SantiagoAChavarroM)

[![CI](https://github.com/SantiagoAChavarroM/configvault/actions/workflows/ci.yml/badge.svg)](https://github.com/SantiagoAChavarroM/configvault/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

ConfigVault backs up the running configuration of network devices over SSH, keeps every
version in a Git repository and detects changes that were not approved. It works from the
command line, a web dashboard and a REST API built with FastAPI.

The project includes a lab of three FRRouting routers in Docker running OSPF, so everything
can be tried without real equipment. CI starts that lab on every push and runs the whole
flow against it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img alt="ConfigVault dashboard: device status, version history and the diff of an unapproved change" src="docs/images/dashboard-light.png">
</picture>

The screenshot comes from the lab: r1 had a planned change that was approved, and r2 was
changed over SSH without approval. The dashboard shows r2 in red and the exact lines that changed.

## Why

Most network outages start with a configuration change. When something breaks, the first
questions are: what changed, on which device, and when? Was the change planned? ConfigVault
answers them by keeping the history of every device in Git and comparing the running
configuration with the last version someone approved.

## How it works

```
 inventory.yaml ──> SSH (Netmiko) ──> clean-up ──> Git vault ──> drift check
                    show running-config            one commit     approved vs current
                                                   per change
```

1. **Collect.** Connects to every device in parallel and reads `show running-config`.
2. **Clean.** Removes lines that change on every read without a real change (banners,
   timestamps, NTP drift), so the history only holds real changes.
3. **Store.** Writes one file per device in a separate Git repository (`vault/`) and commits
   only when a configuration changed.
4. **Approve.** Marks a reviewed version as approved. Approvals are annotated Git tags
   (`approved/<device>`) that record who approved it, when, and a note such as a change ticket.
5. **Detect drift.** Compares the current configuration of each device with its approved
   version and shows exactly which lines changed.

## Features

- SSH collection with [Netmiko](https://github.com/ktbyers/netmiko); one device failing does not stop the others.
- Any device type Netmiko supports (`cisco_ios`, `cisco_nxos`, `juniper_junos`, `arista_eos`...).
- Git history with diffs between any two versions, and approvals that record who and why.
- Drift report with exit codes for automation: `0` compliant, `1` drift or unreachable device.
- Web dashboard: device status, version history, colored diffs, approvals and on-demand backups.
- REST API with interactive documentation, and an optional token for the actions.
- Credentials only from `.env` or environment variables, never from the inventory.
- Docker image (non-root) and a Compose file that runs the API next to the lab.
- 55 offline tests with pytest, ruff for style, and CI on Python 3.10 to 3.13, plus an
  end-to-end test against the FRRouting lab.

## Quick start with the lab

Requirements: Python 3.10+, Git and Docker.

```bash
git clone https://github.com/SantiagoAChavarroM/configvault.git
cd configvault
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[api]"

# SSH credentials for the lab routers (the file is ignored by git)
cp .env.example .env              # then set CONFIGVAULT_PASSWORD to a password of your choice
cp inventory.example.yaml inventory.yaml

docker compose -f lab/docker-compose.yml up -d --build   # three routers, OSPF converges in ~40 s
configvault backup
```

See [lab/README.md](lab/README.md) for the topology and how to log in to the routers.

## Usage

### Back up and compare

```
$ configvault backup
r1               added
r2               added
r3               added
Saved as commit c60afe8 in vault

$ configvault backup               # nothing changed: no new commit
r1               unchanged
r2               unchanged
r3               unchanged
No configuration changed: nothing to commit.
```

After someone changes r2:

```
$ configvault history r2
6b6ee0f  2026-12-03T02:37:36-05:00  Backup - changed: r2
c60afe8  2026-12-03T02:37:27-05:00  Backup - added: r1, r2, r3

$ configvault diff r2
--- r2 @ c60afe8
+++ r2 @ 6b6ee0f
@@ -4,6 +4,11 @@
 hostname r2
 no ipv6 forwarding
 service integrated-vtysh-config
+!
+interface eth1
+ description link to r3
+ ip ospf cost 50
+exit
 !
 interface lo
  ip address 2.2.2.2/32
```

### Approvals and drift

```
$ configvault approve r2 c60afe8 --by santiago --note "Initial lab baseline"
r2: version c60afe8 approved by santiago

$ configvault drift
DEVICE           STATUS         APPROVED  CURRENT   CHANGES
r1               compliant      c60afe8   c60afe8   -
r2               DRIFT          c60afe8   6b6ee0f   +6 -0
r3               compliant      c60afe8   c60afe8   -

1 device(s) changed without approval. Review with `configvault drift --diff`,
then approve the change (`configvault approve <device>`) or restore the approved configuration.
```

`drift` reads every device first, so the report reflects what is running right now. Then
either approve the change (`configvault approve r2`) or restore the approved configuration.
A device is `compliant` again as soon as its configuration matches the approved one.

### Commands

| Command | Description |
|---|---|
| `configvault fetch [-o DIR]` | Read the configurations and print them or save them to a folder (no vault). |
| `configvault backup` | Read every device and commit the configurations that changed. |
| `configvault history NAME` | List the saved versions of a device. |
| `configvault diff NAME [OLD] [NEW]` | Compare two versions; by default, the last change. |
| `configvault show NAME [REV]` | Print a saved configuration. |
| `configvault approve NAME [REV] --by --note` | Mark a version as approved; the latest by default. |
| `configvault drift [--diff] [--offline]` | Report changes that were not approved. `--offline` uses the vault only. |

Common options: `-i/--inventory` (default `inventory.yaml`), `--vault` (default `vault`),
`--env-file` (default `.env`), `-d/--device NAME` (repeatable) and `--timeout`.
Exit codes: `0` success, `1` a device failed or drifted, `2` invalid inventory, credentials or arguments.

## Inventory and credentials

```yaml
defaults:
  device_type: cisco_ios
  port: 22

devices:
  - name: core-r1
    host: 10.0.0.1

  - name: dist-sw1
    host: dist-sw1.example.net
    device_type: arista_eos
```

Each device needs a `name` (also used as its file name in the vault) and a `host`. The SSH
username and password come from `CONFIGVAULT_USERNAME` and `CONFIGVAULT_PASSWORD`, set in the
environment or in `.env`.

## Dashboard and REST API

```bash
configvault-api            # dashboard on http://127.0.0.1:8000, API docs at /docs
```

The dashboard shows how many devices run their approved configuration, a table with the
status, approved and current version of each device, and, for the selected device, its
history and the diff against the approved version. From there a change can be approved
(with a name and a reason) and a new backup can be started. The page refreshes every 30
seconds, follows the system light or dark theme and is available in English or Spanish
(`--lang es`, `CONFIGVAULT_LANG=es` or `?lang=es`). It uses no external scripts or fonts.

![ConfigVault API documentation](docs/images/api-docs.png)

| Endpoint | Description |
|---|---|
| `GET /api/devices` | Inventory with the latest version, approved version and status of each device. |
| `POST /api/backup?device=NAME` | Back up all devices, or only the ones given. |
| `GET /api/devices/{name}/history` | Saved versions of a device. |
| `GET /api/devices/{name}/config?rev=REV` | Configuration at a version. |
| `GET /api/devices/{name}/diff?old=&new=` | Diff between two versions; by default, the last change. |
| `POST /api/devices/{name}/approve` | Approve a version (`{"rev": "HEAD", "by": "...", "note": "..."}`). |
| `GET /api/drift` | Drift report from the vault. |
| `POST /api/drift` | Back up every device, then report drift. |
| `GET /api/config` | Language, version and whether actions need a token (used by the dashboard). |

The server listens on `127.0.0.1` by default. If `CONFIGVAULT_API_TOKEN` is set, the `POST`
endpoints require `Authorization: Bearer <token>`; read endpoints stay open. The dashboard
then shows a field to enter the token, which is kept only in that browser tab.

## Docker

The image is based on `python:3.13-slim`, adds Git and runs as a non-root user. The Compose
file starts the API next to the lab: the container joins the lab's management network and
reaches the routers on their management addresses, as a backup server would on a real
network.

```bash
docker compose -f lab/docker-compose.yml up -d --build   # routers
docker compose up -d --build                             # dashboard and API on http://127.0.0.1:8080
docker compose run --rm api configvault drift            # the same image runs the CLI
```

For your own devices, mount your inventory in `docker-compose.yml` instead of
`lab/inventory.docker.yaml` and remove the `lab-mgmt` network.

## Tests

```bash
pip install -e ".[dev]"
pytest                # offline: SSH sessions are replaced with fakes
lab/e2e.sh            # end-to-end against the FRRouting lab (needs Docker)
```

The unit tests need no network or devices. The vault tests use real Git in a temporary folder.
`lab/e2e.sh` starts the lab, waits for OSPF, takes a backup, approves it, changes a router
without approval, checks that `drift` reports the exact line, restores the router and checks
again. GitHub Actions runs ruff, the tests on Python 3.10 to 3.13, the Docker build and the
end-to-end test.

## Project structure

```
configvault/
├── src/configvault/
│   ├── cli.py              # command line
│   ├── inventory.py        # YAML inventory loading and validation
│   ├── credentials.py      # SSH credentials from .env or the environment
│   ├── models.py           # Device, Credentials and FetchResult
│   ├── collector/
│   │   ├── ssh.py          #   Netmiko session and show running-config
│   │   └── cleanup.py      #   removes lines that change on every read
│   ├── vault/
│   │   ├── repo.py         #   small wrapper around git
│   │   ├── store.py        #   one file per device, history and diffs
│   │   └── drift.py        #   approvals and drift detection
│   └── api/
│       ├── app.py          #   FastAPI application and REST API
│       └── static/         #   dashboard page
├── lab/                    # FRRouting lab: three routers, OSPF, SSH, end-to-end test
├── tests/                  # one test file per module, no devices needed
├── docs/images/            # screenshots
├── .github/workflows/      # CI: lint, tests, Docker build and lab test
├── Dockerfile
├── docker-compose.yml
└── inventory.example.yaml
```

The code is checked with [ruff](https://docs.astral.sh/ruff/) (`ruff check .` and
`ruff format --check .`), which also runs in CI.

## License

MIT. See [LICENSE](LICENSE).
