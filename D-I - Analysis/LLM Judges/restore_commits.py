"""Step 37a: restores, from GitHub, only the commits the LLM judges need.

Usage:
    python3 restore_commits.py

The judges read Git objects at the breaking commit c of each warning and at its first parent,
nothing else. For each of the 78 labelled ASTRAY warnings of the hand check, c and its first
parent are fetched with full file contents (git fetch --depth 2) into the repository's clone
folder in B - Collection/clones, and kept under refs/judge/<sha>. Fetching two commits instead of
the whole history saves disk space; the objects are the same. A commit is accepted only if it
and its first parent are present afterwards. Results are written to restore_log.csv.
"""
import csv
import sqlite3
import subprocess
from datetime import datetime, timezone

from judge_events import CLONES, DB, warnings


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def main():
    db = sqlite3.connect(DB)
    needed = {}
    for w in warnings(db):
        needed.setdefault((w["repository"], w["url"], w["clone_folder"]), set()).add(w["breaking_commit"])
    with open("restore_log.csv", "w", newline="") as f:
        log = csv.writer(f)
        log.writerow(["repository", "commit", "result", "time_utc"])
        for (name, url, folder), shas in sorted(needed.items()):
            target = CLONES / folder
            if not target.exists():
                git("init", "-q", str(target))
                git("-C", str(target), "remote", "add", "origin", url + ".git")
            for sha in sorted(shas):
                have = not git("-C", str(target), "cat-file", "-e", sha + "^1^{commit}").returncode
                if not have:
                    r = git("-C", str(target), "fetch", "-q", "--depth", "2", "--no-tags", "origin",
                            f"{sha}:refs/judge/{sha}")
                    have = not r.returncode and not git("-C", str(target), "cat-file", "-e",
                                                        sha + "^1^{commit}").returncode
                    result = "ok" if have else "failed: " + r.stderr.strip()[:200]
                else:
                    result = "already present"
                log.writerow([name, sha, result, datetime.now(timezone.utc).isoformat(timespec="seconds")])
                f.flush()
                print(f"{name} {sha[:12]}: {result}", flush=True)


if __name__ == "__main__":
    main()
