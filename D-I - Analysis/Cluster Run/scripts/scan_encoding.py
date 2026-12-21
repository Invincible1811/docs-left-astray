"""List the README versions of the study repositories that are not in UTF-8. Changes nothing.

    python scripts/scan_encoding.py      run in the folder readme_study on the cluster
"""
import sqlite3
import subprocess

db = sqlite3.connect("file:project/B - Collection/database/study.db?mode=ro", uri=True)
git = lambda d, *a, **k: subprocess.run(["git", "-C", d, *a], capture_output=True, **k).stdout
bad = scanned = 0
for rid, name, folder, head in db.execute("SELECT repo_id, name, clone_folder, head_commit FROM repository WHERE sample_set = 'study' ORDER BY sample_order").fetchall():
    d = f"repositories/{folder}.git"
    pos = dict(db.execute("SELECT sha, position FROM commit_info WHERE repo_id = ?", (rid,)))
    log = git(d, "log", "--first-parent", "--diff-merges=first-parent", "--no-renames", "--raw", "--no-abbrev",
              "--format=@%H %cs", head, "--", ":(icase,glob)readme*").decode("utf-8", "replace")
    scanned += 1
    for line in log.splitlines():
        if line.startswith("@"):
            sha, day = line[1:].split()
        elif line.startswith(":"):
            meta, path = line.split("\t", 1)
            blob = meta.split()[3]
            if blob.strip("0") and meta.split()[1] in ("100644", "100755"):
                raw = git(d, "cat-file", "-p", blob)
                try:
                    raw.decode("utf-8")
                except UnicodeDecodeError as e:
                    bad += 1
                    kind = "UTF-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else f"byte {raw[e.start]:#x} at {e.start}"
                    print(f"{name}  commit {pos.get(sha)} of {len(pos)}  {day}  {path}  {len(raw)} bytes  {kind}")
print(f"{scanned} repositories scanned; {bad} README versions are not UTF-8.")
