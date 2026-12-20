#!/usr/bin/env bash
# Create the encrypted backup folder in OneDrive and show its password once.
set -euo pipefail
cd "$(dirname "$0")"

CONF=../rclone/rclone.conf
FOLDER="${1:-Listabob Backup (Linux)}"

if ! grep -q '^\[onedrive\]' "$CONF"; then
    echo "ERROR: OneDrive isn't connected yet. See 'Backups' in README.md." >&2
    exit 1
fi
if grep -q '^\[listabob-backup\]' "$CONF"; then
    echo "ERROR: Encryption is already set up. Changing it would make existing backups unreadable." >&2
    exit 1
fi

new_secret() { head -c 32 /dev/urandom | base64 | tr -d '/+=\n' | cut -c1-32; }
obscure() { printf '%s' "$1" | docker run --rm -i rclone/rclone:1 obscure -; }

PASSWORD="$(new_secret)"
SALT="$(new_secret)"
PASSWORD_OBSCURED="$(obscure "$PASSWORD")"
SALT_OBSCURED="$(obscure "$SALT")"

echo
echo "Save BOTH of these in KeePass now. Without them the backups can't be opened."
echo
echo "  Password:        $PASSWORD"
echo "  Salt (password2): $SALT"
echo
read -r -p "Type 'saved' once they are stored: " ANSWER
if [ "$ANSWER" != "saved" ]; then
    echo "Nothing was changed."
    exit 1
fi

cat >> "$CONF" <<EOF

[listabob-backup]
type = crypt
remote = onedrive:$FOLDER
filename_encryption = off
directory_name_encryption = false
password = $PASSWORD_OBSCURED
password2 = $SALT_OBSCURED
EOF
echo "Encryption is set up. Run: docker compose run --rm backup now"
