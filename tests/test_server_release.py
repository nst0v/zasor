"""Safety regressions for the privileged helper; no SSH or service changes."""

import importlib.util
import io
from http.server import BaseHTTPRequestHandler
import os
from pathlib import Path
import socketserver
import sqlite3
import tarfile
import tempfile
import threading
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "server_release", Path(__file__).resolve().parents[1] / "scripts/server_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def archive(entries):
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode="w:gz") as bundle:
        for name, kind, value in entries:
            member = tarfile.TarInfo(name)
            member.type = kind
            if kind == tarfile.REGTYPE:
                payload = value.encode()
                member.size = len(payload)
                member.mode = 0o6755
                bundle.addfile(member, io.BytesIO(payload))
            else:
                member.linkname = value
                bundle.addfile(member)
    result.seek(0)
    return result


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # Exercise ownership checks without requiring the test runner to be root.
        owner = patch.object(release, "ROOT_UID", os.getuid())
        owner.start()
        self.addCleanup(owner.stop)

    def test_rejects_untrusted_commit_arguments(self):
        for value in ("main", "a" * 39, "A" * 40, "../" + "a" * 40, "a" * 40 + ";id"):
            with self.subTest(value=value), self.assertRaises(release.ReleaseError):
                release.validate_sha(value)
        self.assertEqual(release.validate_sha("a" * 40), "a" * 40)

    def test_deploy_rejects_root_service_before_executing_code_or_reading_archive(self):
        for user in ("root\n", "\n", "0\n", "other-user\n"):
            with self.subTest(user=user), patch.object(release, "run") as run, \
                 patch.object(release, "manage") as manage, \
                 patch.object(release.pwd, "getpwnam") as lookup, \
                 self.assertRaises(release.ReleaseError):
                run.return_value.stdout = user
                release.deploy("a" * 40, io.BytesIO(b"invalid archive"))
            manage.assert_not_called()
            lookup.assert_not_called()
        with patch.object(release, "run") as run:
            run.return_value.stdout = "pro4istka\n"
            release.require_runtime_user()

    def test_archive_rejects_escape_links_devices_and_mutable_data(self):
        entries = [
            ("../escape", tarfile.REGTYPE, "bad"),
            ("/tmp/escape", tarfile.REGTYPE, "bad"),
            ("link", tarfile.SYMTYPE, "/etc"),
            ("hardlink", tarfile.LNKTYPE, "/etc/passwd"),
            ("fifo", tarfile.FIFOTYPE, ""),
            ("device", tarfile.CHRTYPE, ""),
            (".env", tarfile.REGTYPE, "secret"),
            (".env.production", tarfile.REGTYPE, "secret"),
            ("db.sqlite3-wal", tarfile.REGTYPE, "database"),
            ("media/photo.jpg", tarfile.REGTYPE, "photo"),
            ("venv/bin/python", tarfile.REGTYPE, "python"),
            (".git/config", tarfile.REGTYPE, "config"),
            ("staticfiles/app.js", tarfile.REGTYPE, "generated"),
        ]
        for number, entry in enumerate(entries):
            with self.subTest(entry=entry), self.assertRaises(release.ReleaseError):
                release.safe_extract(archive([entry]), self.root / str(number))
        self.assertFalse((self.root.parent / "escape").exists())

    def test_archive_accepts_normal_project_and_strips_privileged_mode(self):
        target = self.root / "source"
        release.safe_extract(archive([
            ("config/", tarfile.DIRTYPE, ""),
            ("config/settings.py", tarfile.REGTYPE, "DEBUG = False\n"),
            (".env.example", tarfile.REGTYPE, "EXAMPLE=1\n"),
        ]), target)
        self.assertEqual((target / "config/settings.py").read_text(), "DEBUG = False\n")
        self.assertEqual((target / "config/settings.py").stat().st_mode & 0o7777, 0o755)

    def test_duplicate_archive_files_and_bombs_rejected(self):
        entry = ("manage.py", tarfile.REGTYPE, "payload")
        with self.assertRaises(release.ReleaseError):
            release.safe_extract(archive([entry, entry]), self.root / "duplicates")
        with patch.object(release, "MAX_EXPANDED", 3), self.assertRaises(release.ReleaseError):
            release.safe_extract(archive([entry]), self.root / "bomb")

    def test_code_backup_and_replacement_preserve_secrets_database_media_and_venv(self):
        live, source = self.root / "live", self.root / "source"
        live.mkdir()
        source.mkdir()
        protected = [".env", ".env.production", "db.sqlite3", "db.sqlite3-wal"]
        for name in protected:
            (live / name).write_text("keep")
        for name in ("media", "venv", ".git"):
            (live / name).mkdir()
            (live / name / "keep").write_text("keep")
        (live / "old.py").write_text("old")
        (live / "staticfiles").mkdir()
        (live / "staticfiles/app.css").write_text("old static")
        (source / "new.py").write_text("new")
        bundle = self.root / "backup.tar.gz"
        release.backup_code(live, bundle)
        with tarfile.open(bundle) as content:
            self.assertEqual(set(content.getnames()), {"old.py", "staticfiles", "staticfiles/app.css"})
        release.replace_code(source, live)
        self.assertFalse((live / "old.py").exists())
        self.assertEqual((live / "new.py").read_text(), "new")
        for name in protected:
            self.assertEqual((live / name).read_text(), "keep")
        for name in ("media", "venv", ".git"):
            self.assertEqual((live / name / "keep").read_text(), "keep")

    def test_source_symlink_does_not_delete_live_code(self):
        live, source = self.root / "live", self.root / "source"
        live.mkdir()
        source.mkdir()
        (live / "keep.py").write_text("keep")
        (source / "danger").symlink_to(self.root)
        with self.assertRaises(release.ReleaseError):
            release.replace_code(source, live)
        self.assertEqual((live / "keep.py").read_text(), "keep")

    def test_freeze_rejects_hardlink_without_changing_production_file(self):
        production = self.root / "production.sqlite3"
        production.write_text("private data")
        production.chmod(0o660)
        original = production.stat()
        source = self.root / "source"
        source.mkdir()
        linked = source / "exposed.css"
        os.link(production, linked)
        with patch.object(release.os, "chown") as chown, self.assertRaises(release.ReleaseError):
            release.freeze_tree(source)
        self.assertFalse(any(call.args[0] == linked for call in chown.call_args_list))
        final = production.stat()
        self.assertEqual((final.st_uid, final.st_gid, final.st_mode),
                         (original.st_uid, original.st_gid, original.st_mode))
        self.assertEqual(production.read_text(), "private data")

    def test_destination_symlink_race_cannot_overwrite_outside_file_and_restores_mode(self):
        live, source = self.root / "live", self.root / "source"
        live.mkdir()
        live.chmod(0o3775)
        source.mkdir()
        (live / "old.py").write_text("old")
        (source / "manage.py").write_text("new")
        protected = self.root / "protected"
        protected.write_text("untouched")
        copy = release.copy_exclusive

        def race(incoming, target):
            self.assertEqual(live.stat().st_mode & 0o7777, 0o3755)
            Path(target).symlink_to(protected)
            return copy(incoming, target)

        with patch.object(release, "copy_exclusive", side_effect=race), \
             self.assertRaises(FileExistsError):
            release.replace_code(source, live)
        self.assertEqual(protected.read_text(), "untouched")
        self.assertEqual(live.stat().st_mode & 0o7777, 0o3775)

    def test_backup_rejects_writable_or_unowned_code_before_reading_contents(self):
        live = self.root / "live"
        live.mkdir()
        live.chmod(0o3775)
        code = live / "code"
        code.mkdir()
        entry = code / "unsafe.py"
        entry.write_text("untrusted")
        entry.chmod(0o664)
        with patch.object(release.tarfile, "open") as tar, self.assertRaises(release.ReleaseError):
            release.backup_code(live, self.root / "writable.tar.gz")
        tar.assert_not_called()
        self.assertEqual(live.stat().st_mode & 0o7777, 0o3775)
        entry.chmod(0o644)
        original = Path.lstat

        def unowned(path):
            result = original(path)
            if path == entry:
                fields = list(result)
                fields[4] = os.getuid() + 1
                return os.stat_result(fields)
            return result

        with patch.object(Path, "lstat", unowned), patch.object(release.tarfile, "open") as tar, \
             self.assertRaises(release.ReleaseError):
            release.backup_code(live, self.root / "unowned.tar.gz")
        tar.assert_not_called()
        self.assertEqual(live.stat().st_mode & 0o7777, 0o3775)

    def test_live_lock_restores_original_permissions_after_error(self):
        self.root.chmod(0o3775)
        with self.assertRaisesRegex(RuntimeError, "abort"):
            with release.lock_live(self.root):
                self.assertEqual(self.root.stat().st_mode & 0o7777, 0o3755)
                raise RuntimeError("abort")
        self.assertEqual(self.root.stat().st_mode & 0o7777, 0o3775)

    def test_sqlite_backup_includes_committed_wal_and_is_independent(self):
        database, snapshot = self.root / "live.sqlite3", self.root / "backup.sqlite3"
        with sqlite3.connect(database) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE leads (id INTEGER)")
            db.execute("INSERT INTO leads VALUES (1)")
            db.commit()
            release.backup_sqlite(database, snapshot)
            db.execute("INSERT INTO leads VALUES (2)")
            db.commit()
            with sqlite3.connect(snapshot) as copied:
                self.assertEqual(copied.execute("SELECT id FROM leads").fetchall(), [(1,)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM leads").fetchone(), (2,))
        self.assertEqual(snapshot.stat().st_mode & 0o777, 0o600)

    def test_sqlite_backup_refuses_existing_symlink_destination(self):
        protected = self.root / "protected"
        protected.write_text("untouched")
        target = self.root / "backup.sqlite3"
        target.symlink_to(protected)
        with self.assertRaises(FileExistsError):
            release.backup_sqlite(self.root / "source.sqlite3", target)
        self.assertEqual(protected.read_text(), "untouched")

    def test_prestart_sqlite_restore_preserves_file_permissions(self):
        database, snapshot = self.root / "db.sqlite3", self.root / "backup.sqlite3"
        with sqlite3.connect(database) as db:
            db.execute("CREATE TABLE leads (id INTEGER)")
            db.execute("INSERT INTO leads VALUES (1)")
        database.chmod(0o660)
        release.backup_sqlite(database, snapshot)
        with sqlite3.connect(database) as db:
            db.execute("INSERT INTO leads VALUES (2)")
        release.restore_sqlite(snapshot, database)
        with sqlite3.connect(database) as db:
            self.assertEqual(db.execute("SELECT id FROM leads").fetchall(), [(1,)])
        self.assertEqual(database.stat().st_mode & 0o777, 0o660)

    def test_health_checks_both_pages_over_unix_socket_with_public_host(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append((self.path, self.headers["Host"]))
                self.send_response(200)
                self.end_headers()
                self.wfile.write("<html>АкваГидроСервис</html>".encode())

            def log_message(self, *args):
                pass

        address = str(self.root / "gunicorn.sock")
        with socketserver.UnixStreamServer(address, Handler) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with patch.object(release, "SOCKET", address):
                    release.health()
            finally:
                server.shutdown()
                worker.join()
        self.assertEqual(requests, [("/", release.DOMAIN), ("/kontakty/", release.DOMAIN)])

    def test_health_rejects_error_status_and_unrelated_pages(self):
        for status, body in ((500, "АкваГидроСервис"), (200, "Other site")):
            with self.subTest(status=status), patch.object(release, "UnixHTTPConnection") as client, \
                 patch.object(release.time, "sleep"), self.assertRaises(release.ReleaseError):
                response = client.return_value.getresponse.return_value
                response.status = status
                response.read.return_value = body.encode()
                release.health()

    def test_prestart_failure_restores_database_before_old_service_starts(self):
        calls = []
        with patch.object(release, "service", side_effect=lambda action: calls.append(action)), \
             patch.object(release, "replace_code", side_effect=lambda *args: calls.append("code")), \
             patch.object(release, "restore_sqlite", side_effect=lambda *args: calls.append("database")), \
             patch.object(release, "health", side_effect=lambda: calls.append("health")):
            self.assertTrue(release.recover(self.root, self.root, self.root, started=False, migrated=True))
        self.assertEqual(calls, ["stop", "code", "database", "start", "health"])

    def test_poststart_failure_never_restores_database(self):
        for migrated in (False, True):
            with self.subTest(migrated=migrated), \
                 patch.object(release, "service") as service, \
                 patch.object(release, "replace_code") as code, \
                 patch.object(release, "restore_sqlite") as database, \
                 patch.object(release, "health"):
                restored = release.recover(self.root, self.root, self.root, started=True, migrated=migrated)
                database.assert_not_called()
                self.assertEqual(restored, not migrated)
                if migrated:
                    code.assert_not_called()
                    service.assert_not_called()
                else:
                    code.assert_called_once()

    def test_staging_environment_disables_tracking_and_all_notifications(self):
        env = release.stage_env(self.root, self.root / "test.sqlite3")
        self.assertEqual(env["YANDEX_METRICA_ID"], "0")
        for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "MAX_BOT_TOKEN", "MAX_CHAT_ID", "MAX_USER_ID"):
            self.assertEqual(env[key], "")
        self.assertEqual(env["DATABASE_URL"], "sqlite:///" + str(self.root / "test.sqlite3"))


if __name__ == "__main__":
    unittest.main()
