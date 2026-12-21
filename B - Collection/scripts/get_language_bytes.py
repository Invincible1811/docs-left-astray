"""Retrieve the number of bytes per programming language for each sampled repository.

Purpose
    SEART records only a repository's main language. The GitHub REST API endpoint
    GET /repos/{owner}/{repo}/languages reports the bytes of code per language,
    as measured by GitHub Linguist on the current default branch. Linguist
    excludes vendored and generated code, documentation, binary files, and
    languages of the "data" and "prose" types (e.g. JSON, Markdown).

Method
    Because GitHub measures the current default branch rather than the cloned
    snapshot, the script also retrieves the branch's current latest commit and
    compares it with the HEAD recorded in clone_log.csv. The column
    head_matches_clone = "yes" indicates that the byte counts describe exactly
    the cloned version.

Usage
    python "B - Collection/scripts/get_language_bytes.py"
    Requires an authenticated GitHub CLI (gh auth token); dependencies are
    listed in requirements.txt.

Input
    A - Sample/final_sample.csv, B - Collection/clone_log.csv
Output
    B - Collection/language_bytes.csv     one row per repository and language
    B - Collection/language_summary.csv   one row per repository
    B - Collection/cache_languages/       stored API responses, which make the results reproducible
"""
import csv
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

study_dir = Path(__file__).resolve().parent.parent.parent
sample_file = study_dir / "A - Sample" / "final_sample.csv"
clone_log = study_dir / "B - Collection" / "clone_log.csv"
cache_dir = study_dir / "B - Collection" / "cache_languages"
bytes_file = study_dir / "B - Collection" / "language_bytes.csv"
summary_file = study_dir / "B - Collection" / "language_summary.csv"
cache_dir.mkdir(exist_ok=True)

token = subprocess.run(["gh", "auth", "token"], capture_output=True,
                       text=True).stdout.strip()
if not token:
    sys.exit("GitHub CLI is not logged in. Run: gh auth login")
session = requests.Session()
session.headers.update({"Authorization": f"Bearer {token}",
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"})


def get(url):
    """GET with retries; waits if the hourly rate limit is used up."""
    for attempt in range(1, 4):
        try:
            r = session.get(url, timeout=30)
        except requests.RequestException:
            time.sleep(10 * attempt)
            continue
        if r.status_code in (403, 429) and r.headers.get("X-RateLimit-Remaining") == "0":
            wait = int(r.headers.get("X-RateLimit-Reset", time.time() + 60)) - time.time()
            print(f"     rate limit reached, waiting {int(wait) + 5} seconds")
            time.sleep(max(wait, 0) + 5)
            continue
        if r.status_code == 200:
            return r.json()
        time.sleep(10 * attempt)
    raise RuntimeError(f"GitHub did not answer {url} (last status {r.status_code})")


def fetch(name, branch):
    """Languages plus the branch's current latest commit, cached per repository."""
    path = cache_dir / (name.replace("/", "__") + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    api = f"https://api.github.com/repos/{name}"
    answer = {"retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "languages": get(f"{api}/languages"),
              "github_head": get(f"{api}/branches/{branch}")["commit"]["sha"]}
    path.write_text(json.dumps(answer, indent=1), encoding="utf-8")
    return answer


with open(sample_file, newline="", encoding="utf-8") as f:
    sample = list(csv.DictReader(f))
with open(clone_log, newline="", encoding="utf-8") as f:
    clones = {r["name"]: r for r in csv.DictReader(f)}
missing = [r["name"] for r in sample if clones.get(r["name"], {}).get("status") != "cloned"]
if missing:
    sys.exit(f"{len(missing)} repositories are not cloned yet, e.g. {missing[0]}")

byte_rows, summary_rows = [], []
for r in sample:
    name, c = r["name"], clones[r["name"]]
    a = fetch(name, c["branch"])
    langs = sorted(a["languages"].items(), key=lambda kv: (-kv[1], kv[0]))
    total = sum(b for _, b in langs)
    for lang, b in langs:
        byte_rows.append({"set": r["set"], "order": r["order"], "name": name,
                          "language": lang, "bytes": b,
                          "share": round(b / total, 4) if total else 0})
    top, top_bytes = langs[0] if langs else ("", 0)
    study_langs = sum(b for l, b in langs if l in ("Python", "JavaScript", "TypeScript"))
    match = "yes" if a["github_head"] == c["head_commit"] else "no"
    summary_rows.append({
        "set": r["set"], "order": r["order"], "name": name,
        "language_in_sample": r["language"], "largest_language": top,
        "largest_share": round(top_bytes / total, 4) if total else 0,
        "share_python_js_ts": round(study_langs / total, 4) if total else 0,
        "number_of_languages": len(langs), "total_bytes": total,
        "head_matches_clone": match, "retrieved_at": a["retrieved_at"]})
    print(f"{r['order']:>4} {name:<50} {len(langs):>3} languages  "
          f"largest {top} {summary_rows[-1]['largest_share']:.0%}  same commit: {match}")

with open(bytes_file, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(byte_rows[0]))
    w.writeheader()
    w.writerows(byte_rows)
with open(summary_file, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(summary_rows[0]))
    w.writeheader()
    w.writerows(summary_rows)

differs = [s for s in summary_rows if s["largest_language"] != s["language_in_sample"]]
moved = [s for s in summary_rows if s["head_matches_clone"] == "no"]
print(f"\n{len(summary_rows)} repositories, {len(byte_rows)} language rows")
print(f"Largest language differs from the sample's main language: {len(differs)}")
print(f"Repositories with new commits since cloning: {len(moved)}")
print(f"Saved: {bytes_file.name}, {summary_file.name}")
