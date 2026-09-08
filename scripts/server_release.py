#!/usr/bin/python3
"""Root-owned release helper. Usage: git archive --format=tar.gz HEAD | helper apply SHA.

Install this file outside the checkout. It never executes application code as root,
upgrades packages, or restores the database after the new service has been started.
The existing venv and requirements.lock must have been prepared separately.
"""

from contextlib import contextmanager
import datetime
import fcntl
import grp
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import pwd
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time


LIVE = Path("/var/www/pro4istka")
RELEASES = Path("/var/lib/zasor-deploy/releases")
BACKUPS = Path("/var/backups/pro4istka")
SERVICE = "pro4istka.service"
USER, GROUP = "pro4istka", "pro4istka"
DOMAIN = "xn--80aafbeghwdm3cxacme.xn--p1ai"
SOCKET = "/run/pro4istka/gunicorn.sock"
MAX_ARCHIVE, MAX_EXPANDED, MAX_MEMBERS = 100 * 1024**2, 300 * 1024**2, 20000
PERSISTENT = {"media", "venv", ".venv", ".git"}
ROOT_UID = 0


class ReleaseError(RuntimeError):
    pass


def persistent(name):
    return (name in PERSISTENT or name.startswith("db.sqlite3")
            or (name.startswith(".env") and name != ".env.example"))


def validate_sha(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ReleaseError("Expected a full lowercase 40-character Git commit SHA")
    return value


def safe_extract(archive, destination, *, source=True):
    """Extract regular files only; never use tarfile.extract/extractall as root."""
    destination.mkdir(mode=0o755, parents=True, exist_ok=False)
    count = total = 0
    seen = set()
    with tarfile.open(fileobj=archive, mode="r|gz") as bundle:
        for member in bundle:
            count += 1
            path = PurePosixPath(member.name)
            if (not member.name or path.is_absolute() or ".." in path.parts
                    or not path.parts or member.name in seen
                    or not (member.isdir() or member.isfile())):
                raise ReleaseError("Archive contains unsafe or duplicate paths")
            seen.add(member.name)
            if persistent(path.parts[0]) or (source and path.parts[0] == "staticfiles"):
                raise ReleaseError("Archive contains production data or generated files")
            total += member.size
            if count > MAX_MEMBERS or total > MAX_EXPANDED:
                raise ReleaseError("Expanded archive exceeds the release limit")
            target = destination.joinpath(*path.parts)
            if member.isdir():
                target.mkdir(mode=0o755, parents=True, exist_ok=True)
            else:
                target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
                with bundle.extractfile(member) as incoming, target.open("xb") as out:
                    shutil.copyfileobj(incoming, out)
                target.chmod(0o755 if member.mode & 0o111 else 0o644)


def code_entries(directory):
    return sorted((p for p in directory.iterdir() if not persistent(p.name)),
                  key=lambda p: p.name)


def check_regular_tree(directory):
    for base, dirs, files in os.walk(directory, followlinks=False):
        for name in dirs + files:
            mode = (Path(base) / name).lstat().st_mode
            if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ReleaseError("Code contains a symlink or special file")


def freeze_tree(directory):
    # Lock each parent before inspecting children, so the build user cannot swap paths.
    os.chown(directory, 0, 0, follow_symlinks=False)
    directory.chmod(0o755)
    for entry in directory.iterdir():
        info = entry.lstat()
        mode = info.st_mode
        if stat.S_ISDIR(mode):
            freeze_tree(entry)
        elif stat.S_ISREG(mode):
            if info.st_nlink != 1:
                raise ReleaseError("Built code contains a hardlink")
            os.chown(entry, 0, 0, follow_symlinks=False)
            entry.chmod(0o755 if mode & 0o111 else 0o644)
        else:
            raise ReleaseError("Built code contains a symlink or special file")


def trusted_code(path):
    info = path.lstat()
    if info.st_uid != ROOT_UID or info.st_mode & 0o022:
        raise ReleaseError("Code must be root-owned and not writable by group or others")
    if stat.S_ISDIR(info.st_mode):
        for entry in path.iterdir():
            trusted_code(entry)
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ReleaseError("Code contains a link or special file")


@contextmanager
def lock_live(live):
    descriptor = os.open(live, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        if info.st_uid != ROOT_UID:
            raise ReleaseError("Live directory must be root-owned")
        mode = stat.S_IMODE(info.st_mode)
        os.fchmod(descriptor, mode & ~0o022)
        try:
            yield
        finally:
            os.fchmod(descriptor, mode)
    finally:
        os.close(descriptor)


def backup_code(live, destination):
    with lock_live(live):
        entries = code_entries(live)
        for entry in entries:
            trusted_code(entry)
        with tarfile.open(destination, "w:gz", dereference=False) as bundle:
            for entry in entries:
                bundle.add(entry, arcname=entry.name)


def backup_sqlite(source, destination):
    # Reserve the output before sqlite opens it; never follow an existing target link.
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    if source.is_symlink() or not source.is_file():
        raise ReleaseError("Database source must be a regular file")
    with sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True) as src:
        with sqlite3.connect(destination) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ReleaseError("SQLite backup failed its integrity check")
    destination.chmod(0o600)


def migration_state(database):
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        return set(db.execute("SELECT app, name FROM django_migrations"))


def restore_sqlite(snapshot, database):
    """Only call while service is stopped and no new release has accepted traffic."""
    original = database.stat()
    replacement = database.with_name("db.sqlite3.deploy-restore-" + str(os.getpid()))
    backup_sqlite(snapshot, replacement)
    os.chown(replacement, original.st_uid, original.st_gid)
    replacement.chmod(stat.S_IMODE(original.st_mode))
    for suffix in ("-wal", "-shm", "-journal"):
        database.with_name(database.name + suffix).unlink(missing_ok=True)
    os.replace(replacement, database)


def copy_exclusive(source, target):
    source, target = Path(source), Path(target)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as output, source.open("rb") as incoming:
        shutil.copyfileobj(incoming, output)
        os.fchmod(output.fileno(), stat.S_IMODE(source.stat().st_mode))
    return str(target)


def replace_code(source, live):
    trusted_code(source)
    with lock_live(live):
        for entry in code_entries(live):
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        for entry in code_entries(source):
            target = live / entry.name
            if entry.is_dir():
                shutil.copytree(entry, target, symlinks=True, copy_function=copy_exclusive)
            else:
                copy_exclusive(entry, target)
        for entry in code_entries(live):
            trusted_code(entry)


def run(command, **kwargs):
    return subprocess.run(command, check=True, timeout=600, **kwargs)


def service(action):
    run(["/usr/bin/systemctl", action, SERVICE])


def require_runtime_user():
    result = run(["/usr/bin/systemctl", "show", SERVICE, "--property=User", "--value"],
                 capture_output=True, text=True)
    if result.stdout.strip() != USER:
        raise ReleaseError("Deployment requires the service to run as pro4istka, never root")


def stage_env(work, database):
    return {
        "PATH": "/usr/bin:/bin", "HOME": str(work), "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1",
        "SECRET_KEY": "isolated-release-check-not-a-production-secret",
        "DEBUG": "False", "ALLOWED_HOSTS": f"{DOMAIN},localhost,127.0.0.1,testserver",
        "DATABASE_URL": "sqlite:///" + str(database), "YANDEX_METRICA_ID": "0",
        "YANDEX_METRICA_WEBVISOR": "False", "NOTIFICATION_CHANNEL": "telegram",
        "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "", "MAX_BOT_TOKEN": "",
        "MAX_CHAT_ID": "", "MAX_USER_ID": "",
    }


def manage(source, work, database, *arguments):
    command = ["/usr/sbin/runuser", "-u", USER, "--", "/usr/bin/env", "-i"]
    command += [f"{key}={value}" for key, value in stage_env(work, database).items()]
    command += [str(LIVE / "venv/bin/python"), "manage.py", *arguments]
    run(command, cwd=source)


class UnixHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


def health():
    # No browser/JS and no form submissions: these checks do not record conversions.
    # Check this server directly; external DNS/network failures must not roll back code.
    for attempt in range(12):
        try:
            for path in ("/", "/kontakty/"):
                connection = UnixHTTPConnection("localhost", timeout=5)
                try:
                    connection.request("GET", path, headers={"Host": DOMAIN,
                        "User-Agent": "Zasor-Deployment-Health/1.0"})
                    response = connection.getresponse()
                    body = response.read(2 * 1024**2).decode("utf-8")
                    if response.status != 200 or "АкваГидроСервис" not in body:
                        raise ReleaseError("Application page failed the health check")
                finally:
                    connection.close()
            return
        except Exception:
            if attempt == 11:
                raise ReleaseError("Local application health check failed") from None
            time.sleep(2)


def recover(live, old_code, snapshot, *, started, migrated):
    """The started flag is set BEFORE start, including a partially failed start."""
    if started and migrated:
        print("MANUAL RECOVERY REQUIRED: new migrations and code retained; database NOT restored.",
              file=sys.stderr)
        return False
    service("stop")
    with lock_live(live):
        replace_code(old_code, live)
        if not started:
            restore_sqlite(snapshot, live / "db.sqlite3")
    service("start")
    health()
    return True


def deploy(sha, incoming):
    validate_sha(sha)
    require_runtime_user()
    uid, gid = pwd.getpwnam(USER).pw_uid, grp.getgrnam(GROUP).gr_gid
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    release = RELEASES / f"{stamp}-{sha}"
    backup = BACKUPS / f"{stamp}-{sha}"
    for directory in (LIVE, RELEASES, BACKUPS):
        if directory.is_symlink() or directory.resolve() != directory:
            raise ReleaseError("Deployment paths must not contain symlinks")
    if LIVE.stat().st_uid != 0 or not LIVE.stat().st_mode & stat.S_ISVTX:
        raise ReleaseError("Live directory must be root-owned with its sticky bit set")
    release.mkdir(mode=0o755, parents=True)
    source, work = release / "source", release / "work"
    work.mkdir(mode=0o700)
    with tempfile.TemporaryFile(dir=release) as archive:
        received = 0
        while chunk := incoming.read(1024 * 1024):
            received += len(chunk)
            if received > MAX_ARCHIVE:
                raise ReleaseError("Uploaded archive exceeds the release limit")
            archive.write(chunk)
        archive.seek(0)
        safe_extract(archive, source)
    for required in ("manage.py", "config/settings.py", "requirements.lock"):
        if not (source / required).is_file():
            raise ReleaseError("Release is missing a required project file")
    if (source / "requirements.lock").read_bytes() != (LIVE / "requirements.lock").read_bytes():
        raise ReleaseError("Dependency lock changed; prepare and verify the venv separately first")
    static = source / "staticfiles"
    static.mkdir(mode=0o755)
    os.chown(static, uid, gid)
    test_db = work / "preflight.sqlite3"
    backup_sqlite(LIVE / "db.sqlite3", test_db)
    os.chown(work, uid, gid)
    os.chown(test_db, uid, gid)
    before = migration_state(test_db)
    for args in (("check",), ("makemigrations", "--check", "--dry-run", "--noinput"),
                 ("migrate", "--noinput"), ("collectstatic", "--noinput"), ("test", "--noinput")):
        manage(source, work, test_db, *args)
    migrated = before != migration_state(test_db)
    manage(source, work, test_db, "shell", "-c",
           "from django.test import Client; "
           "assert all(Client().get(p).status_code == 200 for p in ('/', '/kontakty/'))")
    (source / ".release-id").write_text(sha + "\n")
    freeze_tree(source)
    backup.mkdir(mode=0o700, parents=True)
    with tarfile.open(backup / "media.tar.gz", "w:gz", dereference=False) as bundle:
        if (LIVE / "media").exists():
            bundle.add(LIVE / "media", arcname="media")
    state = {"commit": sha, "release": str(release), "migrations": migrated, "status": "prepared"}
    (backup / "release.json").write_text(json.dumps(state, indent=2) + "\n")
    stopped = started = snapshot_ready = False
    try:
        service("stop")
        stopped = True
        backup_code(LIVE, backup / "code.tar.gz")
        with (backup / "code.tar.gz").open("rb") as archive:
            safe_extract(archive, backup / "old-code", source=False)
        backup_sqlite(LIVE / "db.sqlite3", backup / "db.sqlite3")
        snapshot_ready = True
        manage(source, work, LIVE / "db.sqlite3", "migrate", "--noinput")
        replace_code(source, LIVE)
        started = True
        service("start")
        health()
    except BaseException:
        state.update(status="failed", new_service_start_attempted=started)
        (backup / "release.json").write_text(json.dumps(state, indent=2) + "\n")
        if stopped and snapshot_ready:
            recover(LIVE, backup / "old-code", backup / "db.sqlite3",
                    started=started, migrated=migrated)
        elif stopped:
            service("start")
        raise
    state["status"] = "healthy"
    (backup / "release.json").write_text(json.dumps(state, indent=2) + "\n")
    # The preflight copy contains real data and is no longer needed after a release.
    shutil.rmtree(work)
    print(f"DEPLOYED {sha}; backups: {backup}")


def main():
    if os.geteuid() != 0:
        raise ReleaseError("This helper must be installed and invoked through the restricted sudo rule")
    if len(sys.argv) != 3 or sys.argv[1] != "apply":
        raise ReleaseError("Usage: zasor-release apply <40-character-commit>; tar.gz on stdin")
    validate_sha(sys.argv[2])
    os.umask(0o022)
    descriptor = os.open("/run/lock/pro4istka-deploy.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ReleaseError("Another deployment is running") from None
        deploy(sys.argv[2], sys.stdin.buffer)


if __name__ == "__main__":
    try:
        main()
    except (ReleaseError, OSError, tarfile.TarError, subprocess.SubprocessError, sqlite3.Error) as error:
        print(f"DEPLOY FAILED: {error}", file=sys.stderr)
        sys.exit(1)
