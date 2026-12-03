# Lab: three FRRouting routers with OSPF

A small network to try ConfigVault without real equipment. Each router is an
[FRRouting](https://frrouting.org/) container with an SSH server; the SSH user lands directly
in `vtysh`, the router CLI, much like on a Cisco device.

```
        r1 (1.1.1.1)
       /            \
  10.0.12.0/24   10.0.13.0/24
     /                \
  r2 (2.2.2.2) ---- r3 (3.3.3.3)
        10.0.23.0/24
```

| Router | Loopback | SSH from this computer |
|---|---|---|
| r1 | 1.1.1.1 | `ssh -p 2201 netops@127.0.0.1` |
| r2 | 2.2.2.2 | `ssh -p 2202 netops@127.0.0.1` |
| r3 | 3.3.3.3 | `ssh -p 2203 netops@127.0.0.1` |

The links are separate Docker networks and all interfaces run OSPF in area 0. SSH goes through
a management network (172.30.0.0/24) that is not part of OSPF, as in a real network.

## Start

The SSH password comes from `CONFIGVAULT_PASSWORD` in the project's `.env` (see `.env.example`).

```bash
cd lab
docker compose up -d --build
```

OSPF needs about 40 seconds to elect the designated routers and form the adjacencies.

## Check

```bash
docker compose exec r1 vtysh -c "show ip ospf neighbor"   # r2 and r3 in state Full
docker compose exec r1 vtysh -c "show ip route ospf"      # loopbacks of r2 and r3
docker compose exec r1 ping -c 2 -I 1.1.1.1 3.3.3.3
```

## Reset

Every router loads `routers/<name>/frr.conf` when it starts. Changes made over SSH stay until
the container restarts, which makes it easy to simulate an unauthorized change and then go back:

```bash
docker compose restart r2
docker compose down
```

## Files

| File | Purpose |
|---|---|
| `Dockerfile` | FRR image plus an SSH server and `vtysh` as login shell |
| `entrypoint.sh` | Loads the router configuration and creates the SSH user, then starts FRR |
| `daemons`, `vtysh.conf` | FRR settings: `ospfd` enabled, integrated configuration |
| `routers/r*/frr.conf` | Starting configuration of each router |
| `docker-compose.yml` | Routers, links and management network |
| `inventory.docker.yaml` | Routers on their management addresses, for the API container |
| `e2e.sh` | End-to-end test of ConfigVault against this lab (also run in CI) |
