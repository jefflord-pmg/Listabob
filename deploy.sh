#!/usr/bin/env bash
# Update and restart Listabob on the Linux host.
set -euo pipefail
cd "$(dirname "$0")"

# Docker would create missing folders as root, which the app couldn't write to
for dir in ../data ../backups ../rclone; do
    if [ ! -d "$dir" ]; then
        echo "ERROR: $(realpath -m "$dir") doesn't exist. See 'Running in Docker' in README.md." >&2
        exit 1
    fi
done

git pull --ff-only

VERSION="$(date +%Y.%m%d.%H%M)-$(git rev-parse --short HEAD)"
export VERSION

docker compose up -d --build --wait
echo "Listabob $VERSION is running."
