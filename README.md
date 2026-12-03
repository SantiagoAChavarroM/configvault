# ConfigVault

**Author:** Santiago Alejandro Chavarro Murillo  
**GitHub:** [SantiagoAChavarroM](https://github.com/SantiagoAChavarroM)

ConfigVault backs up the running configuration of network devices over SSH, keeps every
version in a Git repository and detects changes that were not approved. A REST API lists the
devices, starts backups and compares versions.

The project includes a small lab of FRRouting routers in Docker running OSPF, so it can be
tried without real equipment.

> In development.

## Quick start

```bash
git clone https://github.com/SantiagoAChavarroM/configvault.git
cd configvault
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
configvault --version
```

## License

MIT. See [LICENSE](LICENSE).
