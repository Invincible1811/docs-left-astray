"""Combine the SEART exports and place the repositories in a reproducible random order.

Purpose
    The sampling frame consists of the SEART GitHub Search exports for Python,
    JavaScript and TypeScript, all retrieved on the same date. The frame is
    shuffled with a fixed seed, and repositories are later screened in that order.

Method
    Each repository receives the key SHA-256("<seed>:" + owner/name in lower case),
    and the frame is sorted by this key. The resulting order is equivalent to a
    seeded random shuffle but, unlike Python's random module, is identical on
    every platform and Python version.

Usage
    python "A - Sample/scripts/shuffle_repositories.py"

Input
    A - Sample/seart_exports/seart_{python,javascript,typescript}_2026-11-29.csv
Output
    A - Sample/shuffled_frame.csv   all repositories in screening order
    A - Sample/shuffle_log.txt      row counts, validation results, SHA-256 checksums
"""
import csv
import hashlib
import platform
import sys
from datetime import datetime
from pathlib import Path

SEED = "20261129"                     # the SEART export date
EXPORT_DATE = "2026-11-29"
LANGUAGES = {"python": "Python", "javascript": "JavaScript",
             "typescript": "TypeScript"}
EXPECTED_ROWS = {"python": 18087, "javascript": 7196, "typescript": 14942}

base = Path(__file__).resolve().parent.parent          # the "A - Sample" folder
log_lines = []


def log(text=""):
    print(text)
    log_lines.append(text)


def sha256_of_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def order_key(full_name):
    return hashlib.sha256(f"{SEED}:{full_name.lower()}".encode("utf-8")).hexdigest()


csv.field_size_limit(sys.maxsize)    # some SEART fields (topics, metrics) are long
log(f"Shuffle repositories: run on {datetime.now():%Y-%m-%d %H:%M} "
    f"(Python {platform.python_version()})")
log(f"Seed: {SEED}")
log("")

rows, seen, duplicates = [], set(), []
for key, language in LANGUAGES.items():
    path = base / "seart_exports" / f"seart_{key}_{EXPORT_DATE}.csv"
    if not path.exists():
        sys.exit(f"Missing file: {path}")
    with open(path, newline="", encoding="utf-8-sig") as f:
        file_rows = list(csv.DictReader(f))

    # Checks: right number of rows, every row has a name, the right language.
    problems = []
    if len(file_rows) != EXPECTED_ROWS[key]:
        problems.append(f"{len(file_rows)} rows, expected {EXPECTED_ROWS[key]}")
    if any(not r.get("name", "").strip() or "/" not in r["name"] for r in file_rows):
        problems.append("some rows have no owner/name")
    wrong_lang = sum(r.get("mainLanguage") != language for r in file_rows)
    if wrong_lang:
        problems.append(f"{wrong_lang} rows not {language}")
    if problems:
        sys.exit(f"{path.name}: " + "; ".join(problems))

    for r in file_rows:
        name = r["name"].strip()
        if name.lower() in seen:
            duplicates.append(name)
            continue
        seen.add(name.lower())
        rows.append({**r, "name": name})
    log(f"{path.name}: {len(file_rows)} rows, checks passed")
    log(f"    SHA-256 {sha256_of_file(path)}")

rows.sort(key=lambda r: order_key(r["name"]))

out = base / "shuffled_frame.csv"
fields = ["rank", "name", "url", "mainLanguage", "license", "stargazers",
          "commits", "lastCommit", "isArchived", "defaultBranch", "order_key"]
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for i, r in enumerate(rows, start=1):
        w.writerow({**r, "rank": i, "url": f"https://github.com/{r['name']}",
                    "order_key": order_key(r["name"])})

log("")
log(f"Duplicates removed: {len(duplicates)}" + (f" {duplicates}" if duplicates else ""))
log(f"Total repositories in shuffled order: {len(rows)}")
log(f"Saved: {out.name}  (SHA-256 {sha256_of_file(out)})")
log("First ten in shuffled order:")
for r in rows[:10]:
    log(f"    {r['name']} - {r['mainLanguage']}")

(base / "shuffle_log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
print("\nLog saved: shuffle_log.txt")
