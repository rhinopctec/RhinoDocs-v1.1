"""Consistent backup of the RhinoDocs data volume.

Usage (inside the container):  python -m app.backup [keep_count]
Creates /data/backups/rhinodocs-YYYYmmdd-HHMMSS.tar.gz containing the database snapshot
and the vault key (.secret_key). Keeps the newest N archives (default 14).
Attached files are kept once in /data/backups/files instead of in every archive.
To restore them, copy that folder back to /data/files.
"""
import glob
import os
import sqlite3
import sys
import tarfile
import tempfile
import time
from datetime import datetime

from .core import DATA_DIR, DATABASE_URL, FILES_DIR


def mirror_files(out_dir):
    """Attached files never change, so a link to each one is enough. Deleted ones are kept for 30 days."""
    target = os.path.join(out_dir, "files")
    os.makedirs(target, exist_ok=True)
    live = {f for f in os.listdir(FILES_DIR) if not f.endswith(".part")} if os.path.isdir(FILES_DIR) else set()
    for name in live - set(os.listdir(target)):
        os.link(os.path.join(FILES_DIR, name), os.path.join(target, name))
    for name in set(os.listdir(target)) - live:
        path = os.path.join(target, name)
        if time.time() - os.stat(path).st_ctime > 30 * 86400:  # changes when the original is deleted
            os.remove(path)


def main(keep=14):
    out_dir = os.path.join(DATA_DIR, "backups")
    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = os.path.join(out_dir, f"rhinodocs-{stamp}.tar.gz")
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(target, "w:gz") as tar:
            if DATABASE_URL.startswith("sqlite:///"):
                src = DATABASE_URL.replace("sqlite:///", "", 1)
                snap = os.path.join(tmp, "rhinodocs.db")
                with sqlite3.connect(src) as s, sqlite3.connect(snap) as d:
                    s.backup(d)  # online, consistent copy
                tar.add(snap, arcname="rhinodocs.db")
            else:
                print("PostgreSQL in use: back up the database with pg_dump; only the vault key is archived here.")
            key = os.path.join(DATA_DIR, ".secret_key")
            if os.path.exists(key):
                tar.add(key, arcname=".secret_key")
    os.chmod(target, 0o600)
    mirror_files(out_dir)
    archives = sorted(glob.glob(os.path.join(out_dir, "rhinodocs-*.tar.gz")))
    for old in archives[:-keep]:
        os.remove(old)
    print(f"Backup written: {target}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 14)
