# Operations

How the live copy of Listabob runs, and how to deploy, back up and recover it.

This repository is public. Keep addresses, logins, tokens and passwords out of this file. They belong in the password manager (see [What to keep in the password manager](#what-to-keep-in-the-password-manager)).

## Overview

```
Browser
   │  https://listabob.jefflord.com
Cloudflare
   │  tunnel "listabob-linux" (outgoing connection, no open ports)
Linux VM, Docker Compose project "listabob"
   ├── cloudflared   forwards requests to http://listabob:8000
   ├── listabob      the app, API and web pages
   └── backup        nightly backups ──► OneDrive (encrypted)
```

- The VM runs Ubuntu under Hyper-V. The containers restart by themselves after a crash or reboot.
- The app is also available on the VM itself at `http://127.0.0.1:8654`. It isn't reachable from the local network.
- There is no Cloudflare Access login in front of the app. Listabob's own password is the only protection, so every data endpoint must require it. `backend/tests/test_security.py` checks this.

### Files on the VM

```
~/listabob/
├── app/        clone of this repository
│   └── .env    TUNNEL_TOKEN and COMPOSE_PROFILES=tunnel (not in git)
├── data/       listabob.db, config.json, uploads, logs
├── backups/    auto/ holds the nightly backups; status.json feeds System Settings
└── rclone/     OneDrive login and backup encryption key
```

Docker is installed as a snap, which can only use folders inside the home directory. Don't move these to `/srv` or `/opt`.

Keep `data/` on a local disk, and never run two copies of the app against it. Reverting the VM to an old checkpoint also rolls the data back.

## Develop and deploy

1. On the development PC, run the backend on port 8000 and the frontend on 5173 (see [README](README.md#backend-setup)). Development uses its own database in `backend/data`.
2. Run the tests, commit and `git push`.
3. On the VM:
   ```bash
   ~/listabob/app/deploy.sh
   ```

`deploy.sh` pulls, rebuilds, restarts and waits until the app is healthy. Expect a few seconds of downtime. The running version is shown in System Settings.

To go back to an earlier version, revert the commit, push, and deploy again.

## Everyday commands

Run these on the VM, from `~/listabob/app`:

```bash
docker compose ps                       # What is running
docker compose logs --tail 50 listabob  # Logs (also: backup, cloudflared)
docker compose restart listabob         # Restart the app
docker compose run --rm backup now      # Back up now
./restore.sh                            # List backups
./restore.sh NAME                       # Restore one
```

## Internet access

The Cloudflare Tunnel `listabob-linux` is managed in the Cloudflare Zero Trust dashboard. Its public hostname `listabob.jefflord.com` points to `http://listabob:8000`, which is the app's name on the Docker network.

To replace the token, put the new one in `.env` as `TUNNEL_TOKEN=...` and run `docker compose up -d`.

## Backups

- **When:** daily at 3:00 AM Eastern, or when you click **Create Backup** in System Settings. The button leaves a request file that the backup container picks up, so the app never has access to OneDrive. If the VM was off, the backup runs when it starts. Failures are retried hourly.
- **What:** the database, `config.json` and uploads.
- **Where:** `~/listabob/backups/auto`, and the `Listabob Backup (Linux)` folder in OneDrive.
- **Kept:** 14 daily, 8 weekly and 12 monthly. Only the newest backup of each day is kept.
- **Checked:** each backup is unpacked and its database verified. Each upload is downloaded again and compared.

Every page of the app shows a warning when the last backup or upload is more than 2 days old, or when the backup status is missing. System Settings shows the times. Nothing is emailed, so the warning is only seen when the app is open.

If uploads fail because the OneDrive login expired, connect from another computer with `ssh -L 53682:localhost:53682 user@host` and run:

```bash
docker run --rm -it --network host --user 1000:1000 -v ~/listabob/rclone:/config/rclone rclone/rclone:1 config reconnect onedrive:
```

### Restoring

`./restore.sh NAME` checks the backup before touching anything and downloads it from OneDrive if it isn't on the VM. It keeps the current data in `~/listabob/data-before-restore-...`; delete that folder once you are happy. The password goes back to what it was when the backup was made.

## Recovering on a new machine

You need the backup encryption password and salt, and the Microsoft account that holds the backups.

1. Install Docker with Compose, and git. Then:
   ```bash
   mkdir -p ~/listabob/{data,backups,rclone} && chmod 700 ~/listabob/{data,backups,rclone}
   git clone https://github.com/jefflord-pmg/Listabob.git ~/listabob/app
   ```
2. Connect OneDrive. Name the remote `onedrive` and pick the personal drive when asked:
   ```bash
   docker run --rm -it --network host --user 1000:1000 -v ~/listabob/rclone:/config/rclone rclone/rclone:1 config
   ```
3. Convert the saved password, then the saved salt, to the form rclone stores. Run this once for each, then paste the value and press Enter followed by Ctrl+D:
   ```bash
   docker run --rm -i rclone/rclone:1 obscure -
   ```
4. Add this to the end of `~/listabob/rclone/rclone.conf`. Don't run `setup-encryption.sh`, which would create a new password:
   ```ini
   [listabob-backup]
   type = crypt
   remote = onedrive:Listabob Backup (Linux)
   filename_encryption = off
   directory_name_encryption = false
   password = <converted password>
   password2 = <converted salt>
   ```
5. Restore the newest backup:
   ```bash
   cd ~/listabob/app
   ./restore.sh
   ./restore.sh NAME
   ```
6. Create `.env` containing the two lines below, run `chmod 600 .env`, then `./deploy.sh`. The token is in the Cloudflare dashboard.
   ```
   TUNNEL_TOKEN=...
   COMPOSE_PROFILES=tunnel
   ```

Make sure the old machine is off first, so the tunnel doesn't send visitors to both.

## Password

- **Change it** in System Settings. This signs out every browser and API client.
- **Forgotten:** add `"password": "a-new-password"` to `~/listabob/data/config.json` and restart the app. It is replaced by a hash on startup.
- Five failed logins block that address for 15 minutes. Restarting the app clears the block.

## Other things that use Listabob

The `listabob_mcp` server on the same VM connects to `http://127.0.0.1:8654`. Its own `config.json` holds the Listabob password, so update it and restart the server after every password change.

## What to keep in the password manager

- Listabob password
- Backup encryption password and salt
- VM address and login
- Microsoft account that holds the backups
- Cloudflare account

## Retired Windows version

Listabob used to run as a Windows app built with `build.bat`. The live copy moved to Linux on 2026-12-19. Don't start the old app: changes made there don't reach the live copy.
