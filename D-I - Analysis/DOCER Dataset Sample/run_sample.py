"""Run ASTRAY (locked tool, no LLM) on the DOCER-dataset projects at the commit DOCER analysed.

Usage:
    python run_sample.py

Input: References/DOCER dataset/readme_findings_projects.csv (Python, JavaScript and TypeScript
projects whose README DOCER reported as outdated). Each project is cloned without a working tree,
moved to DOCER's commit, checked with check_repo.py, and deleted. Reports and databases go to
Reports/; run_log.csv records time and status.
"""
import csv
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PROJECTS = ROOT / "References" / "DOCER dataset" / "readme_findings_projects.csv"
CHECK = ROOT / "C - Tool" / "check_repo.py"
OUT = HERE / "Reports"
LOG = HERE / "run_log.csv"
LANGUAGES = {"Python", "JavaScript", "TypeScript"}


def main():
    OUT.mkdir(exist_ok=True)
    rows = [r for r in csv.DictReader(open(PROJECTS)) if r["language"] in LANGUAGES]
    rows.sort(key=lambda r: float(r["size_mb"]))
    done = {r["project"] for r in csv.DictReader(open(LOG))} if LOG.exists() else set()
    new = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["project", "language", "docer_sha", "status", "seconds", "time_utc"])
        for r in rows:
            if r["project"] in done:
                continue
            start = time.time()
            work = Path(tempfile.mkdtemp(prefix="docer_sample_", dir=HERE))
            clone = work / r["project"].replace("/", "__")
            status = "ok"
            try:
                subprocess.run(["git", "clone", "-q", "--no-checkout", f"https://github.com/{r['project']}", str(clone)],
                               check=True)
                subprocess.run(["git", "-C", str(clone), "reset", "-q", "--soft", r["docer_sha"]], check=True)
                subprocess.run([sys.executable, str(CHECK), str(clone), "--out", str(OUT), "--keep-db"], check=True)
            except subprocess.CalledProcessError as e:
                status = f"failed: {' '.join(e.cmd[:3])}"
            finally:
                shutil.rmtree(work, ignore_errors=True)
            w.writerow([r["project"], r["language"], r["docer_sha"], status, round(time.time() - start),
                        datetime.now(timezone.utc).isoformat(timespec="seconds")])
            f.flush()
            print(r["project"], status, round(time.time() - start), "s", flush=True)


if __name__ == "__main__":
    main()
