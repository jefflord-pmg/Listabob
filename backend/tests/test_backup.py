"""Tests for backup/backup.py, the nightly backup container's script."""
import importlib.util
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).parent.parent.parent / "backup" / "backup.py"
spec = importlib.util.spec_from_file_location("listabob_backup", SCRIPT)
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


def name_for(when: datetime) -> str:
    return f"{backup.PREFIX}{when.strftime(backup.STAMP)}{backup.SUFFIX}"


class BackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.data, self.backups = root / "data", root / "backups"
        self.data.mkdir()
        self.backups.mkdir()
        db = sqlite3.connect(self.data / "listabob.db")
        db.execute("CREATE TABLE items (id TEXT)")
        db.execute("INSERT INTO items VALUES ('a'), ('b')")
        db.commit()
        db.close()
        (self.data / "config.json").write_text("{}")
        patcher = mock.patch.multiple(
            backup,
            DATA_DIR=self.data,
            BACKUP_DIR=self.backups,
            ARCHIVE_DIR=self.backups / "auto",
            STATUS_PATH=self.backups / "status.json",
            REQUEST_PATH=self.backups / "request",
            log=lambda message: None,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_backup_can_be_extracted(self):
        archive = backup.create_backup()
        target = self.backups / "restored"
        backup.extract(archive.name, target)
        self.assertEqual(backup.check_database(target / "listabob.db"), 2)
        self.assertTrue((target / "config.json").exists())

    def test_damaged_database_is_not_backed_up(self):
        (self.data / "listabob.db").write_bytes(b"not a database" * 100)
        self.assertFalse(backup.run(upload_due=False))
        self.assertEqual(list((self.backups / "auto").iterdir()), [])
        self.assertTrue(json.loads((self.backups / "status.json").read_text())["error"])

    def test_failed_upload_keeps_local_backup_and_reports_error(self):
        with mock.patch.object(backup, "upload", side_effect=RuntimeError("offline")):
            self.assertFalse(backup.run())
        status = backup.read_status()
        self.assertEqual(status["error"], "offline")
        self.assertIn("last_backup", status)
        self.assertNotIn("last_upload", status)
        self.assertEqual(len(list((self.backups / "auto").iterdir())), 1)

    def test_request_from_app_runs_even_when_nothing_is_due(self):
        with mock.patch.object(backup, "upload") as upload:
            backup.step(None)
            backup.step(None)
            self.assertEqual(upload.call_count, 1)
            (self.backups / "request").write_text("abc")
            backup.step(None)
            self.assertEqual(upload.call_count, 2)
        self.assertFalse((self.backups / "request").exists())
        self.assertEqual(backup.read_status()["last_request"], "abc")
        self.assertIsNone(backup.read_status()["error"])

    def test_failed_request_is_reported(self):
        (self.backups / "request").write_text("abc")
        with mock.patch.object(backup, "upload", side_effect=RuntimeError("offline")):
            self.assertIsNotNone(backup.step(None))
        status = backup.read_status()
        self.assertEqual((status["last_request"], status["error"]), ("abc", "offline"))

    def test_retention(self):
        newest = datetime(2026, 12, 20, 3)
        names = [name_for(newest - timedelta(days=n)) for n in range(800)]
        deleted = set(backup.names_to_delete(names))
        kept = [n for n in names if n not in deleted]
        self.assertEqual(kept[:14], names[:14])
        self.assertLessEqual(len(kept), 14 + 8 + 12)
        months = {backup.parse_name(n).strftime("%Y-%m") for n in kept}
        self.assertEqual(len(months), 12)
        self.assertEqual(backup.names_to_delete(["notes.txt", names[0]]), [])

    def test_schedule(self):
        now = datetime(2026, 12, 20, 2, tzinfo=timezone.utc)
        self.assertEqual(backup.last_due(now).day, 19)
        self.assertEqual(backup.last_due(now + timedelta(hours=1)).day, 20)


if __name__ == "__main__":
    unittest.main()
