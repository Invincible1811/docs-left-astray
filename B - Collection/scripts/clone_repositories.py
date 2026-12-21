"""Clone the sampled repositories with the full history of their default branch.

Purpose
    The analysis reads the first-parent history of each repository's default
    branch (git rev-list --first-parent) with PyDriller, so every repository is
    cloned locally with its complete history.

Method
    git clone --single-branch --no-tags <url> clones/<owner>__<name>
      --single-branch   only the default branch, the only branch analysed;
      --no-tags         release tags are not used in the analysis.
    No --depth limit is applied, so the full history is retained, and the
    working tree is checked out, as PyDriller's file-history queries require it.
    Each clone is verified (HEAD readable, history countable); a failed clone
    is retried up to three times. Repositories already cloned and verified are
    not cloned again.

Usage
    python "B - Collection/scripts/clone_repositories.py" development
    python "B - Collection/scripts/clone_repositories.py" study
    Dependencies are listed in requirements.txt.

Input
    A - Sample/final_sample.csv
Output
    B - Collection/clones/<owner>__<name>/   one working copy per repository
    B - Collection/clone_log.csv             per repository: clone time, branch,
                                             HEAD commit, number of commits (all and
                                             first-parent), status
"""
import csv
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ATTEMPTS = 3

study_dir = Path(__file__).resolve().parent.parent.parent    # project root
sample_file = study_dir / "A - Sample" / "final_sample.csv"
clones_dir = study_dir / "B - Collection" / "clones"
log_file = study_dir / "B - Collection" / "clone_log.csv"
FIELDS = ["set", "order", "name", "url", "folder", "cloned_at", "branch",
          "default_branch_in_seart", "head_commit", "all_commits", "first_parent_commits",
          "status", "note"]

if len(sys.argv) != 2 or sys.argv[1] not in ("development", "study"):
    sys.exit("Usage: clone_repositories.py {development|study}")
which = sys.argv[1]
clones_dir.mkdir(parents=True, exist_ok=True)
env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}   # non-interactive: no credential prompts


def git(*args, cwd=None, timeout=3600):
    return subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True,
                          text=True, timeout=timeout)


def verify(folder):
    """A clone counts as complete if git can read HEAD and count its history."""
    head = git("rev-parse", "HEAD", cwd=folder)
    count = git("rev-list", "--first-parent", "--count", "HEAD", cwd=folder)
    every = git("rev-list", "--count", "HEAD", cwd=folder)
    branch = git("rev-parse", "--abbrev-ref", "HEAD", cwd=folder)
    if head.returncode or count.returncode:
        return None
    return {"head_commit": head.stdout.strip(), "branch": branch.stdout.strip(),
            "all_commits": int(every.stdout.strip()),
            "first_parent_commits": int(count.stdout.strip())}


# Rows of repositories cloned earlier are retained.
log = {}
if log_file.exists():
    with open(log_file, newline="", encoding="utf-8") as f:
        log = {r["name"]: r for r in csv.DictReader(f)}

with open(sample_file, newline="", encoding="utf-8") as f:
    repos = [r for r in csv.DictReader(f) if r["set"] == which]
print(f"{len(repos)} repositories in the {which} set\n")

for r in repos:
    name = r["name"]
    folder = clones_dir / name.replace("/", "__")
    done = log.get(name, {}).get("status") == "cloned" and verify(folder)
    if done:
        print(f"{r['order']:>4} {name:<50} already cloned")
        continue

    row = {"set": which, "order": r["order"], "name": name, "url": r["url"],
           "folder": folder.name, "default_branch_in_seart": r["default_branch"]}
    note = ""
    for attempt in range(1, ATTEMPTS + 1):
        if folder.exists():
            shutil.rmtree(folder)               # discard an incomplete clone
        result = git("clone", "--single-branch", "--no-tags", r["url"] + ".git",
                     str(folder))
        facts = verify(folder) if result.returncode == 0 else None
        if facts:
            break
        note = (result.stderr.strip().splitlines() or ["unknown error"])[-1]
        print(f"     attempt {attempt} failed: {note}")
        time.sleep(10 * attempt)

    row["cloned_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if facts:
        row.update(facts, status="cloned",
                   note="" if facts["branch"] == r["default_branch"]
                   else "default branch differs from SEART")
        print(f"{r['order']:>4} {name:<50} cloned  {row['first_parent_commits']:>6} "
              f"first-parent commits  branch {row['branch']}")
    else:
        row.update(status="failed", note=note)
        if folder.exists():
            shutil.rmtree(folder)
        print(f"{r['order']:>4} {name:<50} FAILED  {note}")
    log[name] = row
    with open(log_file, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(log.values())

rows = [log[r["name"]] for r in repos if r["name"] in log]
ok = [x for x in rows if x["status"] == "cloned"]
print(f"\n{which} set: {len(ok)} of {len(repos)} cloned, "
      f"{sum(x['status'] == 'failed' for x in rows)} failed, "
      f"{len(repos) - len(rows)} not attempted")
print(f"Log: {log_file.relative_to(study_dir)}")
