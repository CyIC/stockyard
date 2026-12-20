#!/usr/bin/env bash
# Runs on every container start. Forwards Kleopatra's gpg-agent on the Windows host into this
# container so commits are signed with the Windows key; the private key never leaves Windows.
#
# Optional, per developer: /mnt/host-gnupg is the "stockyard-host-gnupg" volume. Unless you bound it
# to Gpg4win's socket folder (one-time setup in .devcontainer/README.md) it is empty, and this
# script does nothing.
set -euo pipefail

HOST_GNUPG=/mnt/host-gnupg
HOST_SOCKET="$HOST_GNUPG/S.gpg-agent.extra"  # the restricted socket GnuPG provides for forwarding
PUBLIC_KEY="$HOST_GNUPG/devcontainer-pubkey.asc"

if [ ! -f "$HOST_SOCKET" ]; then
    echo "gpg forwarding: not set up (optional; see .devcontainer/README.md)."
    exit 0
fi

mkdir -p "$HOME/.gnupg" && chmod 700 "$HOME/.gnupg"
# Fail loudly instead of starting a local agent that has no private keys.
grep -qx 'no-autostart' "$HOME/.gnupg/gpg.conf" 2>/dev/null || echo 'no-autostart' >> "$HOME/.gnupg/gpg.conf"
gpgconf --kill gpg-agent 2>/dev/null || true

setsid -f python3 "$(dirname "$0")/gpg_agent_relay.py" \
    "$(gpgconf --list-dirs agent-socket)" "$HOST_SOCKET" > /tmp/gpg-agent-relay.log 2>&1

if [ ! -f "$PUBLIC_KEY" ]; then
    echo "gpg forwarding: agent relayed, but $PUBLIC_KEY is missing (see .devcontainer/README.md)."
    exit 0
fi
gpg --batch --quiet --import "$PUBLIC_KEY"
KEY=$(gpg --batch --with-colons --list-keys | awk -F: '/^fpr:/ {print $10; exit}')
git config --global user.signingkey "$KEY"
git config --global commit.gpgsign true
git config --global tag.gpgSign true
echo "gpg forwarding: signing with $KEY through the Windows agent (passphrase prompts appear on Windows)."
