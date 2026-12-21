"""Step 37: ablations of the locked detector on the 200 study repositories.

Usage:
    python3 ablations.py

D1 is the full detector, D2 drops commit attribution (every stretch in which an instruction is
invalid is an event, including instructions that were wrong when written), D3 is D1 restricted
to code names (claim type 3), the scope of DOCER. All three were recorded by the locked tool
(readme_drift/drift.py); events count when kept by triage and caused by code drift. The triage
rules are ablated by counting the D1 events each rule removed. Label-based figures use the RQ3
hand check (rq3_items.csv): the 78 labelled ASTRAY warnings and their Drift / No drift labels.
D2's additional events were not sampled for labelling, so their precision is not measured.
R1 against R2 (repair with and without the code change) is reported with RQ4.
Writes "Ablation Results.md" in this folder.
"""
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
DB = HERE.parent.parent / "B - Collection" / "database" / "study.db"
ITEMS = HERE.parent / "Hand Check" / "rq3_items.csv"
TYPES = {1: "Install and build", 2: "Command usage", 3: "Code names", 4: "Paths", 5: "Versions",
         6: "Environment variables", 7: "Links (internal)"}


def main():
    db = sqlite3.connect(DB)
    rows = db.execute(
        "SELECT d.event_id, d.detector, d.claim_id, d.breaking_commit, d.triage, c.repo_id, c.claim_type, "
        "c.presence, ci.position FROM drift_event d JOIN claim c USING(claim_id) "
        "JOIN repository r USING(repo_id) "
        "JOIN commit_info ci ON ci.repo_id = c.repo_id AND ci.sha = d.breaking_commit "
        "WHERE r.sample_set = 'study' AND d.cause = 'code drift'").fetchall()
    n_repos = db.execute("SELECT count(*) FROM repository WHERE sample_set = 'study'").fetchone()[0]

    kept = defaultdict(list)
    for r in rows:
        if r[4] == "kept":
            kept[r[1]].append(r)
    d1_keys = {(r[2], r[3]) for r in rows if r[1] == "D1"}

    # D2 events that D1 does not report, split by why D1 leaves them out
    born, other = 0, 0
    for r in kept["D2"]:
        if (r[2], r[3]) in d1_keys:
            continue
        spans = json.loads(r[7]) if r[7] else []
        starts = {s[0] for i, s in enumerate(spans) if i == 0 or s[0] != spans[i - 1][1] + 1}
        if r[8] in starts:
            born += 1
        else:
            other += 1

    L = ["# Ablation results (step 37)\n",
         "Study set: 200 repositories; events kept by triage, cause code drift.\n",
         "## Detector variants\n",
         "| Detector | Events | Instructions | Repositories with drift | Names the breaking commit |",
         "|---|---|---|---|---|"]
    for det, name, names in (("D1", "D1 full detector", "yes"),
                             ("D2", "D2 without commit attribution", "no"),
                             ("D3", "D3 code names only (DOCER's scope)", "yes")):
        ev = kept[det]
        repos = len({r[5] for r in ev})
        L.append(f"| {name} | {len(ev):,} | {len({r[2] for r in ev}):,} | {repos} of {n_repos} "
                 f"({100 * repos / n_repos:.1f}%) | {names} |")
    extra = born + other
    L += ["",
          f"D2 reports {extra:,} events that D1 does not: {born:,} instructions that were already wrong when "
          f"they were written into the README, and {other:,} that became wrong at a commit that did not change "
          "their evidence file (so no commit can be blamed). Neither kind is drift caused by a code change; "
          "a checker without history would report them all. Their precision was not labelled.\n",
          "D3 keeps the code-name events of D1 only:\n",
          "| Claim type | D1 events | Kept by D3 |", "|---|---|---|"]
    by_type = Counter(r[6] for r in kept["D1"])
    for t in sorted(TYPES):
        L.append(f"| {TYPES[t]} | {by_type[t]} | {by_type[t] if t == 3 else 0} |")
    L.append(f"| All | {len(kept['D1'])} | {by_type[3]} ({100 * by_type[3] / len(kept['D1']):.1f}%) |\n")

    # hand-check labels: ASTRAY warnings (groups both and proposed only)
    items = [r for r in csv.DictReader(open(ITEMS, encoding="utf-8"))
             if r["group"] in ("both", "proposed only")]
    drift = [r for r in items if r["label"] == "Drift"]
    t3 = [r for r in items if r["claim_type"] == "3"]
    t3d = [r for r in t3 if r["label"] == "Drift"]
    L += ["## On the hand-check labels (78 ASTRAY warnings)\n",
          "| Detector | Warnings | Drift | Precision | Confirmed drift found |",
          "|---|---|---|---|---|",
          f"| D1 | {len(items)} | {len(drift)} | {len(drift) / len(items):.2f} | {len(drift)} of {len(drift)} |",
          f"| D3 | {len(t3)} | {len(t3d)} | {len(t3d) / len(t3):.2f} | {len(t3d)} of {len(drift)} "
          f"({100 * len(t3d) / len(drift):.0f}%) |", ""]
    lost = Counter(TYPES[int(r["claim_type"])] for r in drift if r["claim_type"] != "3")
    L.append("Confirmed drift that D3 loses, by type: " +
             ", ".join(f"{k} {v}" for k, v in lost.most_common()) + ".\n")

    # triage rules
    tri = Counter(r[4][:2] for r in rows if r[1] == "D1")
    names = {"T1": "T1 duplicate mention", "F1": "F1 built-in name", "F2": "F2 generated file",
             "F3": "F3 historical mention"}
    total = sum(tri.values())
    L += ["## Triage rules (D1)\n", "| Rule | Events removed |", "|---|---|"]
    for k in ("T1", "F1", "F2", "F3"):
        L.append(f"| {names[k]} | {tri.get(k, 0)} |")
    L.append(f"| Kept | {tri.get('ke', 0)} of {total} |\n")
    L.append("The triage rules were fixed on the development repositories before the study run; the "
             "removed events were not labelled, so the rules' own precision is not measured here.\n")

    (HERE / "Ablation Results.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
