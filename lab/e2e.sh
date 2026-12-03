#!/usr/bin/env bash
# End-to-end test against the FRRouting lab: backup, approval, an unapproved
# change, drift detection and restore. Used by CI; also runs locally.
#
#   lab/e2e.sh    (from the project root, with configvault installed)
set -euo pipefail

cd "$(dirname "$0")/.."
VAULT="$(mktemp -d)/vault"  # never touches the project's own vault
LAB=(docker compose -f lab/docker-compose.yml)

step() { printf '\n== %s\n' "$*"; }
cv() { configvault "$1" -i inventory.example.yaml --vault "$VAULT" "${@:2}"; }

step "Start the lab"
"${LAB[@]}" up -d --build --wait

step "Wait for OSPF: every router needs two neighbors in state Full"
for _ in $(seq 1 30); do
    full=0
    for r in r1 r2 r3; do
        n=$("${LAB[@]}" exec -T "$r" vtysh -c "show ip ospf neighbor" | grep -c Full || true)
        [ "$n" -eq 2 ] && full=$((full + 1))
    done
    [ "$full" -eq 3 ] && break
    sleep 5
done
[ "$full" -eq 3 ] || { echo "OSPF did not converge"; exit 1; }
echo "OSPF converged"

step "First backup and approval"
cv backup
for r in r1 r2 r3; do configvault approve "$r" --vault "$VAULT" --by ci --note "lab baseline"; done
cv drift

step "Unapproved change on r2"
"${LAB[@]}" exec -T r2 vtysh -c "configure terminal" -c "interface lo" -c "description changed-without-approval"
# drift must fail (exit 1) and its diff must show the new line.
if report=$(cv drift --diff); then
    echo "$report"; echo "drift NOT detected"; exit 1
fi
echo "$report"
grep -q "+ description changed-without-approval" <<<"$report" || { echo "change missing from the diff"; exit 1; }
echo "drift detected"

step "Restore r2 and check again"
"${LAB[@]}" restart r2
for _ in $(seq 1 10); do  # SSH needs a few seconds to come back
    cv drift && { echo; echo "End-to-end test passed."; exit 0; }
    sleep 3
done
echo "r2 still reports drift after the restore"; exit 1
