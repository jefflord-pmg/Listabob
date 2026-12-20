#!/usr/bin/env bash
# Restore a backup. With no argument, list the available ones.
#   ./restore.sh listabob-2026-12-20_030000.tar.gz
set -euo pipefail
cd "$(dirname "$0")"

if [ $# -ne 1 ]; then
    docker compose run --rm backup list
    echo
    echo "To restore one: ./restore.sh NAME"
    exit 0
fi

BASE="$(realpath ..)"
NEW="$BASE/data-restoring"
OLD="$BASE/data-before-restore-$(date +%Y%m%d-%H%M%S)"

# Unpack and check the backup first, so a bad one never touches the live data
rm -rf "$NEW"
mkdir -m 700 "$NEW"
if ! docker compose run --rm -v "$NEW:/restore" backup extract "$1" /restore; then
    rm -rf "$NEW"
    echo "ERROR: Couldn't read that backup. Nothing was changed." >&2
    exit 1
fi

docker compose stop listabob backup
mv "$BASE/data" "$OLD"
mv "$NEW" "$BASE/data"
# Recreate, because the old containers are still attached to the moved folder
docker compose up -d --wait --force-recreate listabob backup

echo "Restored $1"
echo "The previous data is in $OLD. Delete it when you no longer need it."
