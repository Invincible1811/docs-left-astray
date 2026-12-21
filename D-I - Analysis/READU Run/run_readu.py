"""Step 32: run READU once on each commit of the 150 hand-check items (locked rule, section 1).

Usage (Docker must be running):
    python3 run_readu.py --test OWNER/NAME SHA    one trial commit, saved under Test/, not scored
    python3 run_readu.py                          all 119 study commits, saved under Output/

READU's published Docker image is run unchanged; only the model is set, with --model and
--filter-model, to DeepSeek V4.1 Flash through the DeepSeek API (the study's "deepseek-flash").
The key is read from the macOS Keychain (deepseek-api-key) and passed to the container in its
environment; it is not written to any file. The image is published for linux/amd64 only and is
run under Docker Desktop's emulation on Apple-silicon Macs, unchanged. Each commit gets its own output folder. A commit
whose run fails (no pipeline.json, an exit code other than 0, or an error in the judge step) is run once more; if it fails
again it is a READU failure. Finished commits are skipped, so the run can be restarted.
Every attempt is logged in run_log.csv; the image digest is recorded in image.txt.
"""
import csv
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import openpyxl

HERE = Path(__file__).parent
SHEET = HERE.parent / "Hand Check" / "Sample 150 - Label Sheet.xlsx"
IMAGE = "ghcr.io/doehyunbaek/readu:latest"
MODEL = "deepseek/deepseek-flash"
TIMEOUT = 45 * 60
PLATFORM = "linux/amd64"          # the only platform the image is published for; emulated on Apple chips
DONE = ("completed", "filtered_out", "no_checkers_enabled")


def commits():
    ws = openpyxl.load_workbook(SHEET, read_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    hdr = rows[0]
    seen = []
    for r in rows[1:]:
        d = dict(zip(hdr, r))
        key = (d["repository"], d["commit"])
        if key not in seen:
            seen.append(key)
    return seen


def folder(root, repo, sha):
    return root / f"{repo.replace('/', '__')}__{sha[:12]}"


def status(out):
    import json
    files = sorted(out.rglob("pipeline.json"), key=lambda p: p.stat().st_mtime)
    if not files:
        return None
    payload = json.loads(files[-1].read_text())
    judge = ((payload.get("judge") or {}).get("out_data")) or {}
    if judge.get("failure_category"):       # the judge step stopped with an error
        return "judge error"
    return payload.get("status")


def key():
    k = os.environ.get("DEEPSEEK_API_KEY")
    if k:
        return k
    return subprocess.run(["security", "find-generic-password", "-s", "deepseek-api-key", "-w"],
                          capture_output=True, text=True, check=True).stdout.strip()


def run_one(repo, sha, out, env, log, attempts=(1, 2)):
    out.mkdir(parents=True, exist_ok=True)
    for attempt in attempts:
        start = time.time()
        cmd = ["docker", "run", "--rm", "--platform", PLATFORM, "--env", "DEEPSEEK_API_KEY",
               "-v", f"{out.resolve()}:/workspace/data/01_logs", IMAGE,
               f"https://github.com/{repo}/commit/{sha}",
               "--model", MODEL, "--filter-model", MODEL,
               "--artifact-root", "/workspace/data/01_logs", "--run-id", "study"]
        try:
            p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TIMEOUT)
            code, tail = p.returncode, (p.stdout + p.stderr)[-4000:]
        except subprocess.TimeoutExpired:
            code, tail = "timeout", ""
        (out / f"console_attempt{attempt}.txt").write_text(tail)
        st = status(out)
        ok = code == 0 and st in DONE
        log.writerow([repo, sha, attempt, code, round(time.time() - start), st or "",
                      datetime.now(timezone.utc).isoformat(timespec="seconds")])
        if ok:
            return st
    return "READU failure"


def main():
    env = dict(os.environ, DEEPSEEK_API_KEY=key())
    subprocess.run(["docker", "pull", "--platform", PLATFORM, IMAGE], check=True)
    digest = subprocess.run(["docker", "image", "inspect", "--format", "{{index .RepoDigests 0}}", IMAGE],
                            capture_output=True, text=True, check=True).stdout.strip()

    if len(sys.argv) == 4 and sys.argv[1] == "--test":
        repo, sha = sys.argv[2], sys.argv[3]
        out = folder(HERE / "Test", repo, sha)
        (HERE / "Test").mkdir(exist_ok=True)
        with open(HERE / "Test" / "test_log.csv", "a", newline="") as f:
            print(f"Trial on {repo} {sha[:12]} with {digest}")
            print("Result:", run_one(repo, sha, out, env, csv.writer(f)), "- files in", out)
        return

    (HERE / "image.txt").write_text(f"{digest}\nmodel {MODEL}\nstarted "
                                    f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}\n")
    todo = commits()
    new = not (HERE / "run_log.csv").exists()
    with open(HERE / "run_log.csv", "a", newline="") as f:
        log = csv.writer(f)
        if new:
            log.writerow(["repository", "commit", "attempt", "exit", "seconds", "status", "time_utc"])
        done = sum(1 for r, s in todo if status(folder(HERE / "Output", r, s)) in DONE)
        print(f"{len(todo)} commits; {done} already finished. Image {digest}")
        for i, (repo, sha) in enumerate(todo, 1):
            out = folder(HERE / "Output", repo, sha)
            if status(out) in DONE:
                continue
            # a commit that already had its first attempt gets only the one retry
            tries = (2,) if status(out) is not None else (1, 2)
            result = run_one(repo, sha, out, env, log, tries)
            f.flush()
            print(f"{i} of {len(todo)}  {repo}  {sha[:12]}  {result}", flush=True)
    print("Finished. Next: python3 score_readu.py")


if __name__ == "__main__":
    main()
