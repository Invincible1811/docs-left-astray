"""Combine the sampling outputs into one list of every repository in the frame,
and write one list per sample set.

Purpose
    Each repository exported from SEART appears once, with the stage it reached:
    sampling frame -> screened for eligibility -> eligible -> study or development
    set. The list documents the path from the sampling frame to the final sample
    in a single table.

Columns
    rank                 position in the shuffled order (shuffled_frame.csv)
    name                 owner/name as exported from SEART
    current_name         owner/name on GitHub at screening (renamed repositories)
    language_seart       main language recorded by SEART
    licence_seart        licence recorded by SEART
    licence_spdx         licence identified by GitHub at screening (SPDX id)
    stars, commits, last_commit, archived_seart, default_branch   SEART values
    screened             yes if checked for eligibility, no if beyond the stopping point
    eligibility          eligible | ineligible | not screened
    exclusion_reason     first criterion failed (ineligible repositories only)
    sample_set           study | development | (empty)
    sample_order         1-200 study, 201-220 development
    head_commit          commit of the cloned snapshot (sampled repositories only)

Usage
    python "A - Sample/scripts/build_master_list.py"

Input
    A - Sample/shuffled_frame.csv, A - Sample/eligibility_results.csv,
    A - Sample/final_sample.csv, B - Collection/clone_log.csv
Output
    A - Sample/master_list.csv       every repository in the frame (columns above)
    A - Sample/study_set.csv         the 200 study repositories
    A - Sample/development_set.csv   the 20 development repositories
    The two set files contain: sample_order, rank, name, name_in_seart, url,
    language, licence_spdx, stars, commits_seart, commits_first_parent,
    last_commit, default_branch, head_commit.
"""
import csv
import sys
from collections import Counter
from pathlib import Path

study_dir = Path(__file__).resolve().parent.parent.parent
A = study_dir / "A - Sample"
csv.field_size_limit(sys.maxsize)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


frame = read_csv(A / "shuffled_frame.csv")
screened = {r["rank"]: r for r in read_csv(A / "eligibility_results.csv")}
sample = {r["rank"]: r for r in read_csv(A / "final_sample.csv")}
clone_file = study_dir / "B - Collection" / "clone_log.csv"
clones = {r["name"]: r for r in read_csv(clone_file)} if clone_file.exists() else {}

FIELDS = ["rank", "name", "current_name", "language_seart", "licence_seart", "licence_spdx",
          "stars", "commits", "last_commit", "archived_seart", "default_branch",
          "screened", "eligibility", "exclusion_reason", "sample_set", "sample_order",
          "head_commit"]
rows = []
for r in frame:
    e = screened.get(r["rank"], {})
    s = sample.get(r["rank"], {})
    rows.append({
        "rank": r["rank"], "name": r["name"],
        "current_name": e.get("current_name", ""),
        "language_seart": r["mainLanguage"], "licence_seart": r["license"],
        "licence_spdx": e.get("licence_spdx", ""),
        "stars": r["stargazers"], "commits": r["commits"], "last_commit": r["lastCommit"],
        "archived_seart": r["isArchived"], "default_branch": r["defaultBranch"],
        "screened": "yes" if e else "no",
        "eligibility": e.get("status", "not screened"),
        "exclusion_reason": e.get("reason", ""),
        "sample_set": s.get("set", ""), "sample_order": s.get("order", ""),
        "head_commit": clones.get(s.get("name", ""), {}).get("head_commit", ""),
    })

# Consistency with the sampling outputs
assert len(rows) == len(frame)
assert sum(r["screened"] == "yes" for r in rows) == len(screened)
assert sum(r["eligibility"] == "eligible" for r in rows) == len(sample)
assert all(r["eligibility"] == "eligible" for r in rows if r["sample_set"])

out = A / "master_list.csv"
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)

SET_FIELDS = ["sample_order", "rank", "name", "name_in_seart", "url", "language",
              "licence_spdx", "stars", "commits_seart", "commits_first_parent",
              "last_commit", "default_branch", "head_commit"]
for set_name, file_name in (("study", "study_set.csv"), ("development", "development_set.csv")):
    members = [s for s in sample.values() if s["set"] == set_name]
    members.sort(key=lambda s: int(s["order"]))
    with open(A / file_name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SET_FIELDS)
        w.writeheader()
        for s in members:
            c = clones.get(s["name"], {})
            w.writerow({"sample_order": s["order"], "rank": s["rank"], "name": s["name"],
                        "name_in_seart": s["name_in_seart"], "url": s["url"],
                        "language": s["language"], "licence_spdx": s["licence_spdx"],
                        "stars": s["stargazers"], "commits_seart": s["commits"],
                        "commits_first_parent": c.get("first_parent_commits", ""),
                        "last_commit": s["lastCommit"], "default_branch": s["default_branch"],
                        "head_commit": c.get("head_commit", "")})

counts = Counter(r["eligibility"] for r in rows)
sets = Counter(r["sample_set"] for r in rows if r["sample_set"])
print(f"Sampling frame:        {len(rows):>6}")
print(f"Screened:              {len(screened):>6}")
print(f"  eligible:            {counts['eligible']:>6}  (study {sets['study']}, development {sets['development']})")
print(f"  ineligible:          {counts['ineligible']:>6}")
print(f"Not screened:          {counts['not screened']:>6}")
print(f"Saved: {out.relative_to(study_dir)}, A - Sample/study_set.csv, "
      f"A - Sample/development_set.csv")
