#!/bin/sh
# Prepare a lab router, then hand over to FRR's own start script.
set -eu

USERNAME="${CONFIGVAULT_USERNAME:-netops}"
if [ -z "${CONFIGVAULT_PASSWORD:-}" ]; then
    echo "CONFIGVAULT_PASSWORD is not set (see .env.example)" >&2
    exit 1
fi

# Start from the configuration in the repository on every boot, so the lab
# always comes back to a known state. Changes made over SSH live until restart.
cp /lab/frr.conf /etc/frr/frr.conf
chown frr:frr /etc/frr/frr.conf

# SSH user whose shell is the router CLI. frrvty is the group allowed to use vtysh.
if ! id "$USERNAME" >/dev/null 2>&1; then
    adduser -D -s /usr/bin/vtysh -G frrvty "$USERNAME"
fi
echo "$USERNAME:$CONFIGVAULT_PASSWORD" | chpasswd >/dev/null

# Host keys are created per container, not baked into the image.
ssh-keygen -A >/dev/null
/usr/sbin/sshd

exec /usr/lib/frr/docker-start
