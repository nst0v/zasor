#!/usr/bin/python3
"""One-time root setup; preserves data, takes backups and restores service config on failure.

Run from a root-owned directory containing scripts/ and deploy/, with the public
deploy key path as the only argument. Never run this automatically from a release.
"""
import datetime
import importlib.util
import os
from pathlib import Path
import pwd
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile

LIVE = Path('/var/www/pro4istka')
UNIT = Path('/etc/systemd/system/pro4istka.service')
NGINX = Path('/etc/nginx/sites-available/pro4istka')
ROOT = Path(__file__).resolve().parents[1]


def run(*command):
    return subprocess.run(command, check=True, timeout=120)


def save(path, content, mode=0o644, uid=0, gid=0):
    temporary = path.with_name(path.name + '.zasor-setup')
    with temporary.open('x') as stream:
        stream.write(content)
    os.chown(temporary, uid, gid)
    temporary.chmod(mode)
    os.replace(temporary, path)


def ensure_user(name, home, shell):
    try:
        return pwd.getpwnam(name)
    except KeyError:
        run('/usr/sbin/useradd', '--system', '--user-group', '--create-home',
            '--home-dir', home, '--shell', shell, name)
        return pwd.getpwnam(name)


def main():
    if os.geteuid() != 0 or len(sys.argv) != 2:
        raise SystemExit('Usage as root: bootstrap_server.py /path/to/public-key.pub')
    public_key = Path(sys.argv[1]).read_text().strip()
    if not re.fullmatch(r'ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?', public_key):
        raise SystemExit('Expected one public ed25519 key')
    if LIVE.is_symlink() or not (LIVE / '.env').is_file():
        raise SystemExit('Unexpected production layout')
    if shutil.disk_usage(LIVE).free < 512 * 1024**2:
        raise SystemExit('Not enough free space for bootstrap backups')
    spec = importlib.util.spec_from_file_location('zasor_release', ROOT / 'scripts/server_release.py')
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = Path('/var/backups/pro4istka') / ('bootstrap-' + stamp)
    backup.mkdir(mode=0o700, parents=True)
    for source, name in ((UNIT, 'pro4istka.service'), (NGINX, 'nginx.conf'), (LIVE / '.env', 'environment')):
        shutil.copy2(source, backup / name)
        (backup / name).chmod(0o600)
    with sqlite3.connect((LIVE / 'db.sqlite3').as_uri() + '?mode=ro', uri=True) as source:
        with sqlite3.connect(backup / 'db.sqlite3') as target:
            source.backup(target)
            assert target.execute('PRAGMA quick_check').fetchone() == ('ok',)
    with tarfile.open(backup / 'media.tar.gz', 'w:gz') as archive:
        archive.add(LIVE / 'media', arcname='media')

    app = ensure_user('pro4istka', '/var/lib/pro4istka', '/usr/sbin/nologin')
    deploy = ensure_user('zasor-deploy', '/var/lib/zasor-deploy', '/bin/sh')
    # Root controls both the forced command and its authorization file.
    deploy_home = Path(deploy.pw_dir)
    os.chown(deploy_home, 0, 0)
    deploy_home.chmod(0o755)
    ssh_dir = deploy_home / '.ssh'
    ssh_dir.mkdir(mode=0o750, exist_ok=True)
    os.chown(ssh_dir, 0, deploy.pw_gid)
    ssh_dir.chmod(0o750)
    save(ssh_dir / 'authorized_keys',
         'restrict,command="/usr/local/sbin/zasor-ssh" ' + public_key + '\n',
         0o640, gid=deploy.pw_gid)
    for relative, destination in (('scripts/server_release.py', '/usr/local/sbin/zasor-release'),
                                  ('scripts/ssh_deploy.py', '/usr/local/sbin/zasor-ssh')):
        save(Path(destination), (ROOT / relative).read_text(), 0o755)
    sudo_rule = Path('/etc/sudoers.d/zasor-deploy')
    save(sudo_rule, 'zasor-deploy ALL=(root) NOPASSWD: /usr/local/sbin/zasor-release apply *\n', 0o440)
    run('/usr/sbin/visudo', '-cf', str(sudo_rule))
    releases = deploy_home / 'releases'
    releases.mkdir(mode=0o755, exist_ok=True)
    os.chown(releases, 0, 0)

    os.chown(LIVE, 0, app.pw_gid)
    LIVE.chmod(0o3775)
    database = LIVE / 'db.sqlite3'
    os.chown(database, app.pw_uid, app.pw_gid)
    database.chmod(0o660)
    for directory in (LIVE / 'media', Path('/var/log/pro4istka')):
        directory.mkdir(parents=True, exist_ok=True)
        for base, dirs, files in os.walk(directory, followlinks=False):
            os.chown(base, app.pw_uid, app.pw_gid)
            for name in files:
                os.chown(Path(base) / name, app.pw_uid, app.pw_gid, follow_symlinks=False)
    # Initial production checkout was root-owned; preserve that trust for the helper.
    helper.check_regular_tree(ROOT)
    for entry in helper.code_entries(LIVE):
        if entry.is_symlink() or entry.stat().st_nlink != 1 and entry.is_file():
            raise SystemExit('Unexpected linked production code; inspect before bootstrap')
        if entry.is_dir():
            helper.freeze_tree(entry)
        else:
            os.chown(entry, 0, 0)
            entry.chmod(0o755 if entry.stat().st_mode & 0o111 else 0o644)

    env_lines = (LIVE / '.env').read_text().splitlines()
    env_lines = [line for line in env_lines if not line.startswith(('YANDEX_METRICA_ID=', 'YANDEX_METRICA_WEBVISOR='))]
    env_lines += ['YANDEX_METRICA_ID=112393621', 'YANDEX_METRICA_WEBVISOR=False']
    old_proxy, new_proxy = 'unix:/run/pro4istka.sock', 'unix:/run/pro4istka/gunicorn.sock'
    nginx_text = NGINX.read_text()
    if nginx_text.count(old_proxy) != 1 and nginx_text.count(new_proxy) != 1:
        raise SystemExit('Unexpected nginx upstream; inspect before changing it')
    try:
        save(LIVE / '.env', '\n'.join(env_lines) + '\n', 0o640, gid=app.pw_gid)
        save(UNIT, (ROOT / 'deploy/pro4istka.service').read_text())
        save(NGINX, nginx_text.replace(old_proxy, new_proxy))
        run('/usr/sbin/nginx', '-t')
        run('/usr/bin/systemctl', 'daemon-reload')
        run('/usr/bin/systemctl', 'stop', 'pro4istka.service')
        for suffix in ('', '-wal', '-shm', '-journal'):
            sidecar = LIVE / ('db.sqlite3' + suffix)
            if sidecar.exists():
                if sidecar.is_symlink():
                    raise RuntimeError('Unexpected SQLite sidecar symlink')
                os.chown(sidecar, app.pw_uid, app.pw_gid)
                sidecar.chmod(0o660)
        run('/usr/bin/systemctl', 'start', 'pro4istka.service')
        helper.health()
        run('/usr/bin/systemctl', 'reload', 'nginx')
    except BaseException:
        shutil.copy2(backup / 'pro4istka.service', UNIT)
        shutil.copy2(backup / 'nginx.conf', NGINX)
        shutil.copy2(backup / 'environment', LIVE / '.env')
        os.chown(LIVE / '.env', 0, 0)
        run('/usr/bin/systemctl', 'daemon-reload')
        run('/usr/bin/systemctl', 'restart', 'pro4istka.service')
        run('/usr/bin/systemctl', 'reload', 'nginx')
        raise
    print('BOOTSTRAP OK; configuration/data backups:', backup)


if __name__ == '__main__':
    main()
