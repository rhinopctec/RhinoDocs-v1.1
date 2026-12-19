"""Consistent backup of the RhinoDocs data volume.

Usage (inside the container):  python -m app.backup [keep_count]
Creates /data/backups/rhinodocs-YYYYmmdd-HHMMSS.tar.gz containing the database snapshot
and the vault key (.secret_key). Keeps the newest N archives (default 14).
"""
import glob
import os
import sqlite3
import sys
import tarfile
import tempfile
from datetime import datetime

from .core import DATA_DIR, DATABASE_URL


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
    archives = sorted(glob.glob(os.path.join(out_dir, "rhinodocs-*.tar.gz")))
    for old in archives[:-keep]:
        os.remove(old)
    print(f"Backup written: {target}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 14)
