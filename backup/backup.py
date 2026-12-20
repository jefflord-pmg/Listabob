"""
Listabob backups.

    backup.py loop                   Back up nightly (the container's default)
    backup.py now                    Back up and upload immediately
    backup.py list                   Show local and off-machine backups
    backup.py extract NAME FOLDER    Unpack a backup, downloading it if needed

Each backup is a .tar.gz with the database, config.json and uploads. It is
checked after it is written, kept locally, and copied to an encrypted rclone
remote. Progress is written to status.json, which the app shows in settings.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get("LISTABOB_DATA_DIR", "/data"))
BACKUP_DIR = Path(os.environ.get("LISTABOB_BACKUP_DIR", "/backups"))
ARCHIVE_DIR = BACKUP_DIR / "auto"
STATUS_PATH = BACKUP_DIR / "status.json"
REQUEST_PATH = BACKUP_DIR / "request"
REMOTE = os.environ.get("BACKUP_REMOTE", "listabob-backup:")
HOUR = int(os.environ.get("BACKUP_HOUR", "3"))

KEEP_DAILY = 14
KEEP_WEEKLY = 8
KEEP_MONTHLY = 12
RETRY_AFTER = timedelta(hours=1)
POLL_SECONDS = 3

PREFIX = "listabob-"
SUFFIX = ".tar.gz"
STAMP = "%Y-%m-%d_%H%M%S"


def log(message: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}", flush=True)


# --- Status ---------------------------------------------------------------

def read_status() -> dict:
    try:
        return json.loads(STATUS_PATH.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def write_status(**changes) -> None:
    status = {**read_status(), **changes}
    temp = STATUS_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(status, indent=2))
    os.replace(temp, STATUS_PATH)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- Retention ------------------------------------------------------------

def parse_name(name: str) -> datetime | None:
    if not (name.startswith(PREFIX) and name.endswith(SUFFIX)):
        return None
    try:
        return datetime.strptime(name[len(PREFIX):-len(SUFFIX)], STAMP)
    except ValueError:
        return None


def names_to_delete(names: list[str]) -> list[str]:
    """Keep the newest backup of each recent day, week and month that has one."""
    dated = sorted(((when, n) for n in names if (when := parse_name(n))), reverse=True)
    keep = set()
    for period, limit in (("%Y-%m-%d", KEEP_DAILY), ("%G-%V", KEEP_WEEKLY), ("%Y-%m", KEEP_MONTHLY)):
        seen = set()
        for when, name in dated:
            key = when.strftime(period)
            if key not in seen and len(seen) < limit:
                seen.add(key)
                keep.add(name)
    return [name for _, name in dated if name not in keep]


# --- Local backup ---------------------------------------------------------

def check_database(path: Path) -> int:
    """Fail unless the database is intact. Returns the number of items."""
    db = sqlite3.connect(path)
    try:
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"Database integrity check failed: {result}")
        return db.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    finally:
        db.close()


def create_backup() -> Path:
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    for leftover in ARCHIVE_DIR.glob("*.partial"):
        leftover.unlink()

    archive = ARCHIVE_DIR / f"{PREFIX}{datetime.now().strftime(STAMP)}{SUFFIX}"
    partial = archive.with_name(archive.name + ".partial")

    with tempfile.TemporaryDirectory() as temp:
        # SQLite's backup API gives a consistent copy while the app is running
        snapshot = Path(temp) / "listabob.db"
        source = sqlite3.connect(f"file:{DATA_DIR / 'listabob.db'}?mode=ro", uri=True, timeout=30)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        items = check_database(snapshot)

        with tarfile.open(partial, "w:gz") as tar:
            tar.add(snapshot, "listabob.db")
            tar.add(DATA_DIR / "config.json", "config.json")
            if (DATA_DIR / "uploads").is_dir():
                tar.add(DATA_DIR / "uploads", "uploads")

        # Prove the finished file can be restored before counting it as a backup
        check_folder = Path(temp) / "check"
        unpack(partial, check_folder)
        if check_database(check_folder / "listabob.db") != items:
            raise RuntimeError("The backup doesn't match the database it was made from")

    os.replace(partial, archive)
    log(f"Created {archive.name} ({items} items, {archive.stat().st_size // 1024} KB)")

    for name in names_to_delete([p.name for p in ARCHIVE_DIR.iterdir()]):
        (ARCHIVE_DIR / name).unlink()
        log(f"Removed old local backup {name}")
    return archive


def unpack(archive: Path, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(folder, filter="data")


# --- Off-machine copy -----------------------------------------------------

def rclone(*args: str) -> str:
    result = subprocess.run(
        ["rclone", "--retries", "3", "--timeout", "2m", *args],
        capture_output=True, text=True, timeout=1800,
    )
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines()
        raise RuntimeError(f"rclone {args[0]} failed: {lines[-1][:300] if lines else 'unknown error'}")
    return result.stdout


def remote_is_configured() -> bool:
    return REMOTE in rclone("listremotes").split()


def list_remote() -> list[str]:
    return [name for name in rclone("lsf", "--files-only", REMOTE).splitlines() if parse_name(name)]


def upload() -> None:
    if not remote_is_configured():
        raise RuntimeError("Off-machine backup isn't set up. Run setup-encryption.sh")
    rclone("mkdir", REMOTE)
    # copy, not sync: losing local files must never delete the remote ones
    rclone("copy", "--include", f"{PREFIX}*{SUFFIX}", str(ARCHIVE_DIR), REMOTE)
    # Download and compare, which also proves the encryption settings work
    newest = max(p.name for p in ARCHIVE_DIR.iterdir() if parse_name(p.name))
    rclone("check", "--one-way", "--download", "--include", newest, str(ARCHIVE_DIR), REMOTE)
    log(f"Uploaded and verified {newest}")

    for name in names_to_delete(list_remote()):
        rclone("deletefile", f"{REMOTE}{name}")
        log(f"Removed old uploaded backup {name}")


# --- Commands -------------------------------------------------------------

def run(backup_due: bool = True, upload_due: bool = True) -> bool:
    """Do whatever is due. A failed upload doesn't undo a good local backup."""
    try:
        if backup_due:
            archive = create_backup()
            write_status(last_backup=utc_now(), last_file=archive.name)
        if upload_due:
            upload()
            write_status(last_upload=utc_now())
    except Exception as error:
        log(f"ERROR: {error}")
        write_status(error=str(error), last_error=utc_now())
        return False
    write_status(error=None)
    return True


def last_due(now: datetime) -> datetime:
    due = now.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    return due if due <= now else due - timedelta(days=1)


def is_older(value: str | None, than: datetime) -> bool:
    return value is None or datetime.fromisoformat(value) < than


def take_request() -> str | None:
    """Pick up a request left by the app's Create Backup button."""
    try:
        request_id = REQUEST_PATH.read_text()
        REQUEST_PATH.unlink()
        return request_id
    except FileNotFoundError:
        return None


def step(last_failure: datetime | None) -> datetime | None:
    """Do one round of work. Returns when the last failure was, if it still matters."""
    request_id = take_request()
    if request_id:
        log("Backup requested from the app")
        succeeded = run()
        write_status(last_request=request_id)
        return None if succeeded else datetime.now()

    status = read_status()
    due = last_due(datetime.now().astimezone())
    backup_due = is_older(status.get("last_backup"), due)
    upload_due = is_older(status.get("last_upload"), due)
    waiting = last_failure and datetime.now() - last_failure < RETRY_AFTER
    if (backup_due or upload_due) and not waiting:
        return None if run(backup_due, upload_due) else datetime.now()
    return last_failure


def loop() -> None:
    log(f"Backing up daily at {HOUR:02d}:00, off-machine copy to {REMOTE}")
    last_failure = None
    while True:
        last_failure = step(last_failure)
        time.sleep(POLL_SECONDS)


def list_backups() -> None:
    local = {p.name for p in ARCHIVE_DIR.iterdir() if parse_name(p.name)} if ARCHIVE_DIR.is_dir() else set()
    try:
        remote = set(list_remote()) if remote_is_configured() else set()
    except RuntimeError as error:
        log(f"WARNING: {error}")
        remote = set()
    for name in sorted(local | remote, reverse=True):
        places = [label for label, names in (("local", local), ("off-machine", remote)) if name in names]
        print(f"{name}  {', '.join(places)}")


def extract(name: str, folder: Path) -> None:
    if not parse_name(name):
        raise SystemExit(f"Not a backup name: {name}")
    with tempfile.TemporaryDirectory() as temp:
        archive = ARCHIVE_DIR / name
        if not archive.exists():
            log("Not stored locally, downloading")
            archive = Path(temp) / name
            rclone("copyto", f"{REMOTE}{name}", str(archive))
        checked = Path(temp) / "checked"
        unpack(archive, checked)
        items = check_database(checked / "listabob.db")
        shutil.copytree(checked, folder, dirs_exist_ok=True)
    log(f"Extracted {name} ({items} items)")


def main(args: list[str]) -> None:
    os.umask(0o077)
    match args:
        case ["loop"]:
            loop()
        case ["now"]:
            sys.exit(0 if run() else 1)
        case ["list"]:
            list_backups()
        case ["extract", name, folder]:
            extract(name, Path(folder))
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
