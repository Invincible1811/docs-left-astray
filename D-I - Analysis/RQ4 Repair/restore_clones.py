"""Restores the study repositories needed for RQ4 from GitHub, without working files.

Usage:
    python restore_clones.py NAME [NAME ...]

Each repository is cloned into B - Collection/clones/<clone folder>, its HEAD is pinned to
the frozen commit of the study database, and the clone is accepted only if that commit and
its first-parent count match the database. Results are appended to restore_log.csv.
"""
import csv
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DB = ROOT / "B - Collection" / "database" / "study.db"
CLONES = ROOT / "B - Collection" / "clones"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def main(names):
    db = sqlite3.connect(DB)
    log = HERE / "restore_log.csv"
    new = not log.exists()
    with open(log, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["repository", "frozen_commit", "result", "time_utc"])
        for name in names:
            url, head, folder, n = db.execute("SELECT url, head_commit, clone_folder, commits_first_parent "
                                              "FROM repository WHERE name = ?", (name,)).fetchone()
            target = CLONES / folder
            if target.exists():
                result = "already present"
            else:
                r = git("clone", "-q", "--no-checkout", url + ".git", str(target))
                if r.returncode:
                    result = "clone failed: " + r.stderr.strip()[:200]
                elif git("-C", str(target), "cat-file", "-e", head + "^{commit}").returncode:
                    result = "frozen commit missing"
                else:
                    git("-C", str(target), "update-ref", "refs/heads/frozen", head)
                    git("-C", str(target), "symbolic-ref", "HEAD", "refs/heads/frozen")
                    count = git("-C", str(target), "rev-list", "--first-parent", "--count", head).stdout.strip()
                    result = "ok" if count == str(n) else f"first-parent count {count}, database {n}"
            w.writerow([name, head, result, datetime.now(timezone.utc).isoformat(timespec="seconds")])
            f.flush()
            print(f"{name}: {result}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
