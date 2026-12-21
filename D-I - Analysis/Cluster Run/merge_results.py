"""Check cluster results, or merge them into the study database. Run on the laptop.

    python merge_results.py compare <folder>    compare development results with the study database
    python merge_results.py merge <folder>      back up the database, then add the study results

Claims and events get new numbers when merged, and references between events are updated, so
results of different jobs cannot collide. A repository merged twice replaces itself.
"""
import json
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
from result_content import BY_REPO, columns, content  # noqa: E402

STUDY = Path(__file__).resolve().parents[2]
DATABASE = STUDY / "B - Collection" / "database" / "study.db"
LOCK = json.loads((STUDY / "C - Tool" / "Lock Record.json").read_text())


def locked(fingerprint, name):
    """Made by the locked version, or by an earlier one whose repair cannot affect this repository."""
    valid = LOCK["fingerprint"]
    for repair in reversed(LOCK["repairs"]):
        if fingerprint == valid:
            return True
        if not repair.get("affects") or name in repair["affects"]:
            return False
        valid = repair["replaces"]
    return fingerprint == valid


def opened(path):
    """A result file, checked: made by the locked tool, at the frozen commit."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    record = dict(db.execute("SELECT name, value FROM run_record"))
    repo_id, name, commit = main.execute("SELECT repo_id, name, head_commit FROM repository WHERE name = ?",
                                         (record["repository"],)).fetchone()
    if not locked(record["lock"], name) or record["commit"] != commit:
        sys.exit(f"{path.name}: not made by the locked tool at the frozen commit.")
    return db, repo_id, name, record


def merge(db, repo_id):
    own = "(SELECT claim_id FROM claim WHERE repo_id = ?)"
    for table in ("drift_event", "check_result"):
        main.execute(f"DELETE FROM {table} WHERE claim_id IN {own}", (repo_id,))
    for table in ("claim", *BY_REPO):
        main.execute(f"DELETE FROM {table} WHERE repo_id = ?", (repo_id,))
    for table in BY_REPO:
        names = columns(main, table)
        main.executemany(f"INSERT INTO {table} ({','.join(names)}) VALUES ({','.join('?' * len(names))})",
                         db.execute(f"SELECT {','.join(names)} FROM {table}").fetchall())
    claims, events = {}, {}
    next_claim = main.execute("SELECT COALESCE(MAX(claim_id), 0) FROM claim").fetchone()[0]
    next_event = main.execute("SELECT COALESCE(MAX(event_id), 0) FROM drift_event").fetchone()[0]
    for old, in db.execute("SELECT claim_id FROM claim ORDER BY claim_id"):
        claims[old] = next_claim = next_claim + 1
    for old, in db.execute("SELECT event_id FROM drift_event ORDER BY event_id"):
        events[old] = next_event = next_event + 1
    for table in ("claim", "check_result", "drift_event"):
        names = columns(main, table)
        for row in db.execute(f"SELECT {','.join(names)} FROM {table}").fetchall():
            row = dict(zip(names, row))
            row["claim_id"] = claims[row["claim_id"]]
            if table == "drift_event":
                row["event_id"] = events[row["event_id"]]
                row["triage"] = re.sub(r"(?<=^T1 duplicate of event )\d+", lambda m: str(events[int(m[0])]),
                                       row["triage"] or "") or None
            main.execute(f"INSERT INTO {table} ({','.join(names)}) VALUES ({','.join('?' * len(names))})",
                         [row[n] for n in names])


if len(sys.argv) != 3 or sys.argv[1] not in ("compare", "merge"):
    sys.exit(__doc__)
main = sqlite3.connect(DATABASE)
files = sorted(Path(sys.argv[2]).glob("*.db"))
if not files:
    sys.exit("No result files in that folder.")
if sys.argv[1] == "compare":
    for path in files:
        db, repo_id, name, record = opened(path)
        if main.execute("SELECT sample_set FROM repository WHERE repo_id = ?", (repo_id,)).fetchone()[0] != "development":
            continue
        here, there = content(main, repo_id), content(db, repo_id)
        for table in here:
            print(f"{name}  {table:<15} {len(here[table]):>6} here, {len(there[table]):>6} cluster: "
                  f"{'identical' if here[table] == there[table] else 'DIFFERENT'}")
    sys.exit()
backup = DATABASE.with_name(f"study before merge {datetime.now():%Y-%m-%d %H%M%S}.db")
with sqlite3.connect(backup) as copy:
    main.backup(copy)
print(f"Backup: {backup.name}")
with main:                                           # all or nothing
    merged = 0
    for path in files:
        db, repo_id, name, record = opened(path)
        if main.execute("SELECT sample_set FROM repository WHERE repo_id = ?", (repo_id,)).fetchone()[0] != "study":
            continue
        merge(db, repo_id)
        merged += 1
print(f"Merged {merged} study repositories. Database check: {main.execute('PRAGMA quick_check').fetchone()[0]}; "
      f"broken references: {len(main.execute('PRAGMA foreign_key_check').fetchall())}")
