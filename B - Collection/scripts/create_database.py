"""Create the study database and load the repository-level data.

Purpose
    All study data are stored in a single SQLite database, defined in
    B - Collection/database/schema.sql, and exported to CSV for publication.

Method
    The script loads the data available after sampling and cloning:
      repository    one row per sampled repository: sample set, licence, language,
                    stars, commit counts, first and last commit dates (committer
                    dates of the first-parent history), HEAD commit, README path;
      commit_info   every first-parent commit of every clone: SHA, position,
                    committer date and the first line of the commit message, with
                    @user names and merge-source names removed and lines containing
                    an e-mail address withheld (author names and e-mail addresses
                    are not stored);
      language      bytes per language from the GitHub REST API.
    The remaining tables (claim, check_result, link_check, drift_event,
    evaluation_label, evaluation_repair) are created empty and are filled by
    the detection and evaluation steps.
    Each clone is checked against clone_log.csv before loading. An existing
    database is not overwritten.

Usage
    python "B - Collection/scripts/create_database.py"
    Dependencies are listed in requirements.txt.

Input
    A - Sample/final_sample.csv, A - Sample/cache/, B - Collection/clone_log.csv,
    B - Collection/language_bytes.csv, B - Collection/clones/
Output
    B - Collection/database/study.db
"""
import csv
import re
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

study_dir = Path(__file__).resolve().parent.parent.parent
A = study_dir / "A - Sample"
B = study_dir / "B - Collection"
db_file = B / "database" / "study.db"
schema_file = B / "database" / "schema.sql"

if db_file.exists():
    sys.exit(f"{db_file.name} already exists; nothing was changed.")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


sample = read_csv(A / "final_sample.csv")
clones = {r["name"]: r for r in read_csv(B / "clone_log.csv")}
languages = read_csv(B / "language_bytes.csv")
if len(sample) != 220 or any(clones.get(r["name"], {}).get("status") != "cloned" for r in sample):
    sys.exit("final_sample.csv and clone_log.csv do not describe 220 cloned repositories.")


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")   # needs a letter domain ending
MENTION = re.compile(r"(?<![\w/])@[A-Za-z0-9][A-Za-z0-9-]*(?![\w/-])")   # not @scope/package
MERGE_FROM = re.compile(r"(pull request \S*#\d+) from \S+", re.IGNORECASE)
MERGE_OF = re.compile(r"(Merge (?:remote-tracking )?branch '[^']*') of \S+", re.IGNORECASE)


def clean_subject(subject):
    """First line of a commit message without e-mail addresses or user names."""
    subject = MERGE_FROM.sub(r"\1", subject)      # "... from user/branch"
    subject = MERGE_OF.sub(r"\1", subject)        # "... of github.com:user/repo"
    if EMAIL.search(subject):
        # an e-mail address in a subject is almost always an attribution
        # ("Patch contributed by <name> <address>"), so the whole line is withheld
        return "<withheld: contained an e-mail address>"
    return MENTION.sub("@<user>", subject).strip()


def first_parent_history(folder):
    """(sha, committer date, cleaned subject) of every first-parent commit, oldest first."""
    out = subprocess.run(["git", "-C", str(folder), "log", "--first-parent", "--reverse",
                          "--format=%H%x1f%cI%x1f%s%x1e", "HEAD"],
                         capture_output=True, text=True, check=True,
                         encoding="utf-8", errors="replace").stdout
    history = []
    for record in out.split("\x1e"):
        record = record.strip("\n")
        if record:
            sha, date, subject = record.split("\x1f")
            history.append((sha, date, clean_subject(subject)))
    return history


db = sqlite3.connect(db_file)
try:
    db.executescript(schema_file.read_text(encoding="utf-8"))
    repo_ids = {}
    for r in sample:
        c = clones[r["name"]]
        cached = json.loads((A / "cache" / (r["name_in_seart"].replace("/", "__") + ".json"))
                            .read_text(encoding="utf-8"))
        gh = cached["repo"]
        history = first_parent_history(B / "clones" / c["folder"])
        if history[-1][0] != c["head_commit"] or len(history) != int(c["first_parent_commits"]):
            raise SystemExit(f"{r['name']}: clone differs from clone_log.csv")
        repo_ids[r["name"]] = gh["id"]
        db.execute("INSERT INTO repository VALUES "
                   "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (gh["id"], r["name"], r["name_in_seart"], r["set"], int(r["order"]),
                    int(r["rank"]), r["url"], r["licence_spdx"], r["language"],
                    int(r["stargazers"]), int(r["commits"]), int(c["all_commits"]),
                    len(history), history[0][1], history[-1][1], c["branch"],
                    c["head_commit"], c["cloned_at"], c["folder"], cached["readme_path"]))
        db.executemany("INSERT INTO commit_info VALUES (?,?,?,?,?)",
                       [(gh["id"], sha, i, date, subject)
                        for i, (sha, date, subject) in enumerate(history, 1)])
        print(f"{r['order']:>4} {r['name']:<50} {len(history):>6} commits loaded")
    db.executemany("INSERT INTO language VALUES (?,?,?,?)",
                   [(repo_ids[l["name"]], l["language"], int(l["bytes"]), float(l["share"]))
                    for l in languages])
    db.commit()
except BaseException:
    db.close()
    db_file.unlink()
    raise

def count(table, where=""):
    return db.execute(f"SELECT COUNT(*) FROM {table} {where}").fetchone()[0]


print(f"\nrepository {count('repository')} rows "
      f"(study {count('repository', 'WHERE sample_set = ' + repr('study'))}, "
      f"development {count('repository', 'WHERE sample_set = ' + repr('development'))})")
print(f"commit_info {count('commit_info')} rows")
print(f"language {count('language')} rows")
print(f"Integrity check: {db.execute('PRAGMA integrity_check').fetchone()[0]}, "
      f"foreign-key problems: {len(db.execute('PRAGMA foreign_key_check').fetchall())}")
print(f"Saved: {db_file.relative_to(study_dir)}")
db.close()
