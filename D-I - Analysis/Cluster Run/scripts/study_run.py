"""Run the locked detector on the cluster, one repository at a time.

    fetch trial|study     copy the repositories from GitHub into repositories/ and check that
                          each contains the frozen commit with the frozen number of commits
    pending trial|study   names of the fetched repositories that have no result yet
    detect owner/name     run the detector on one repository; saves results/<name>.db
    status trial|study    progress; packs the results when every repository is finished
    compare <folder>      compare the results of an earlier version in that folder with results/

Instead of trial or study, names can be given: "owner/name owner/name".
trial is one development repository, whose result must equal the one already in the study
database, and three study repositories. A Git commit identifier covers the content and the
whole history before it, so a copy that holds the frozen commit is the frozen repository.
Each detector run works in its own temporary folder with its own copy of the database.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from result_content import content

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "project"
DATABASE = PROJECT / "B - Collection" / "database" / "study.db"
COPIES, RESULTS, ZIPS = ROOT / "repositories", ROOT / "results", ROOT / "zips"
TRIAL = ["mollie/mollie-api-node", "wakatime/wakaq", "orsinium-labs/svg.py", "ZenGuard-AI/fast-llm-security-guardrails"]
QUIET = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
BY_REPO = ["readme_version", "readme_flag", "readme_piece", "claim"]       # result tables with repo_id
BY_CLAIM = ["check_result", "drift_event"]                                 # result tables with claim_id


def git(*args, check=True):
    return subprocess.run(["git", *map(str, args)], env=QUIET, capture_output=True, text=True, check=check)


def rows(which):
    """(name, folder, url, frozen commit, first-parent commits) of the chosen repositories."""
    with sqlite3.connect(DATABASE) as db:
        all_rows = db.execute("SELECT name, clone_folder, url, head_commit, commits_first_parent, sample_set "
                              "FROM repository ORDER BY sample_order").fetchall()
    if which == "trial":
        return [r[:5] for name in TRIAL for r in all_rows if r[0] == name]
    if which == "study":
        return [r[:5] for r in all_rows if r[5] == "study"]
    chosen = [r[:5] for r in all_rows if r[0] in which.split()]
    if chosen and len(chosen) == len(which.split()):
        return chosen
    sys.exit("Choose trial, study, or repository names.")


def problem(copy, commit, count):
    """None if the copy holds the frozen commit and history, otherwise what is wrong."""
    if git("-C", copy, "cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode:
        return "the frozen commit is not in the repository"
    found = git("-C", copy, "rev-list", "--first-parent", "--count", commit, check=False).stdout.strip()
    return None if found == str(count) else f"{found} first-parent commits instead of {count}"


def fetch(which):
    COPIES.mkdir(exist_ok=True)
    failed = []
    chosen = rows(which)
    for n, (name, folder, url, commit, count) in enumerate(chosen, 1):
        copy, part = COPIES / f"{folder}.git", COPIES / f"{folder}.part"
        if copy.exists():
            continue
        wrong = ""
        for attempt in range(3):
            shutil.rmtree(part, ignore_errors=True)
            archive = ZIPS / f"{folder}.zip"
            if archive.exists():                     # frozen copy brought from storage
                with tempfile.TemporaryDirectory(dir=ROOT) as t:
                    with zipfile.ZipFile(archive) as z:
                        history = [m for m in z.namelist() if ".git/" in m and "node_modules/" not in m]
                        z.extractall(t, history)     # the Git history only, not the working files
                    source = next(p for p in Path(t).rglob(".git") if (p / "HEAD").exists())
                    done = git("clone", "--bare", "--quiet", source, part, check=False)
            else:
                done = git("clone", "--bare", "--single-branch", "--no-tags", "--quiet", url, part, check=False)
            wrong = (done.stderr.strip().splitlines() or ["copy failed"])[-1] if done.returncode else \
                problem(part, commit, count)
            if not done.returncode:
                break
            time.sleep(20 * (attempt + 1))
        if wrong:
            shutil.rmtree(part, ignore_errors=True)
            failed.append((folder, wrong))
        else:
            part.rename(copy)
        print(f"{n:>3} of {len(chosen)}  {name:<50} {'FAILED: ' + wrong if wrong else 'ok'}", flush=True)
    print(f"\n{len(chosen) - len(failed)} of {len(chosen)} ready.")
    if failed:
        (ROOT / "failed.txt").write_text("".join(f"{f}.zip\t{w}\n" for f, w in failed))
        print("These need the frozen zip in the folder zips/ (list in failed.txt):")
        print("\n".join(f"  {f}.zip   ({w})" for f, w in failed))


def detect(name):
    started = time.monotonic()
    with sqlite3.connect(DATABASE) as db:
        repo_id, folder, commit = db.execute("SELECT repo_id, clone_folder, head_commit FROM repository "
                                             "WHERE name = ?", (name,)).fetchone()
    RESULTS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=os.environ.get("SLURM_TMPDIR")) as t:
        work = Path(t) / "project"
        shutil.copytree(PROJECT, work)
        tool, database = work / "C - Tool", work / "B - Collection" / "database" / "study.db"
        lock = subprocess.run([sys.executable, "lock.py"], cwd=tool, capture_output=True, text=True)
        if lock.returncode:
            sys.exit(lock.stdout + lock.stderr)
        clone = work / "B - Collection" / "clones" / folder
        clone.parent.mkdir(exist_ok=True)
        git("clone", "--quiet", "--no-checkout", COPIES / f"{folder}.git", clone)
        git("-C", clone, "checkout", "--quiet", "--detach", commit)
        run = subprocess.run([sys.executable, "detect.py", "--repo", name], cwd=tool, capture_output=True, text=True)
        print(run.stdout + run.stderr)
        if run.returncode:
            sys.exit(f"The detector stopped on {name}.")
        with sqlite3.connect(database) as db:        # keep this repository only
            for table in BY_CLAIM:
                db.execute(f"DELETE FROM {table} WHERE claim_id NOT IN (SELECT claim_id FROM claim WHERE repo_id = ?)",
                           (repo_id,))
            for table in [*BY_REPO, "commit_info", "language", "repository"]:
                db.execute(f"DELETE FROM {table} WHERE repo_id <> ?", (repo_id,))
            db.execute("CREATE TABLE run_record (name TEXT, value TEXT)")
            db.executemany("INSERT INTO run_record VALUES (?, ?)", {
                "repository": name, "commit": commit, "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "seconds": str(round(time.monotonic() - started)), "git": git("--version").stdout.strip(),
                "python": sys.version.split()[0],
                "lock": json.loads((tool / "Lock Record.json").read_text())["fingerprint"]}.items())
        db.close()
        db = sqlite3.connect(database, isolation_level=None)
        db.execute("VACUUM")
        db.close()
        part = RESULTS / f"{folder}.part"
        shutil.copy(database, part)
        part.rename(RESULTS / f"{folder}.db")
    print(f"Finished {name} in {round(time.monotonic() - started)} s")


def status(which):
    chosen = rows(which)
    missing = [r[0] for r in chosen if not (RESULTS / f"{r[1]}.db").exists()]
    print(f"{len(chosen) - len(missing)} of {len(chosen)} repositories finished.")
    if missing:
        print("Not finished: " + ", ".join(missing[:15]) + (f" and {len(missing) - 15} more" if len(missing) > 15 else ""))
        return
    pack = ROOT / f"results_{which}.tar.gz"
    with tarfile.open(pack, "w:gz") as tar:
        for r in chosen:
            tar.add(RESULTS / f"{r[1]}.db", arcname=f"results_{which}/{r[1]}.db")
    print(f"All finished. Packed: {pack}")


def compare(folder):
    same, different, new, waiting = 0, [], [], 0
    for name, clone, *_ in rows("study"):
        before, after = ROOT / folder / f"{clone}.db", RESULTS / f"{clone}.db"
        if not after.exists():
            waiting += 1
        elif not before.exists():
            new.append(name)
        else:
            found = []
            for path in (before, after):
                with sqlite3.connect(path) as db:
                    found.append(content(db, db.execute("SELECT repo_id FROM repository").fetchone()[0]))
                db.close()
            tables = [t for t in found[0] if found[0][t] != found[1][t]]
            same += not tables
            if tables:
                different.append(f"{name} ({', '.join(tables)})")
    print(f"Identical in both versions: {same}\nDifferent: {len(different)}\n"
          f"Only in the new version: {len(new)}\nNot finished yet: {waiting}")
    print("\n".join(f"  DIFFERENT {d}" for d in different))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("fetch", "pending", "detect", "status", "compare"):
        sys.exit(__doc__)
    command, value = sys.argv[1:]
    if command == "pending":
        print("\n".join(r[0] for r in rows(value) if (COPIES / f"{r[1]}.git").exists()
                        and not (RESULTS / f"{r[1]}.db").exists()))
    else:
        {"fetch": fetch, "detect": detect, "status": status, "compare": compare}[command](value)
