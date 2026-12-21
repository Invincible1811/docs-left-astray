"""Compare ASTRAY with DOCER's published README findings on the DOCER-dataset sample.

Usage:
    python compare.py

For each DOCER finding in a README (a code element reported as outdated at DOCER's commit), the
claims ASTRAY extracted at that commit are searched for the element as a whole word, and the finding
is classed as: flagged by ASTRAY (open drift), extracted and valid, extracted and not checkable, or
not extracted as an instruction. ASTRAY's own open drift at that commit is counted by claim type.
Writes findings.csv, astray_open_drift.csv and Comparison Results.md in this folder.
"""
import csv
import glob
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent.parent / "References" / "DOCER dataset"
TYPES = {1: "install/build", 2: "command usage", 3: "code names", 4: "paths", 5: "versions",
         6: "environment variables", 7: "links"}


def docer_findings():
    out = defaultdict(list)
    for ds in ["top1000", "google"]:
        status = {r["project"].replace("/", "_"): r["project"] for r in csv.DictReader(open(DATASET / f"{ds}_status.csv"))}
        for f in glob.glob(str(DATASET / "report" / ds / "outdated" / "*_outdated.csv")):
            key = Path(f).name[:-len("_outdated.csv")]
            for r in csv.DictReader(open(f, encoding="utf-8", errors="replace")):
                if r["page_type"] == "repo" and r["page_name"] == "README.md":
                    out[status[key]].append(r["code_element"])
    return out


def latest_status(db, claim_id):
    row = db.execute("SELECT cr.status FROM check_result cr JOIN commit_info ci ON ci.sha = cr.commit_sha "
                     "WHERE cr.claim_id = ? ORDER BY ci.position DESC LIMIT 1", (claim_id,)).fetchone()
    return row[0] if row else "not checked"


def main():
    docer = docer_findings()
    log = {r["project"]: r for r in csv.DictReader(open(HERE / "run_log.csv"))}
    findings, open_rows = [], []
    for project, entry in log.items():
        if entry["status"] != "ok":
            continue
        dbs = sorted(glob.glob(str(HERE / "Reports" / f"{project.replace('/', '__')} - *.db")))
        db = sqlite3.connect(dbs[-1])
        head = db.execute("SELECT head_commit FROM repository").fetchone()[0]
        claims = db.execute("SELECT claim_id, claim_type, text FROM claim WHERE last_seen_commit = ?", (head,)).fetchall()
        open_drift = {cid for (cid,) in db.execute(
            "SELECT claim_id FROM drift_event WHERE detector = 'D1' AND triage = 'kept' AND censored = 1 "
            "AND cause = 'code drift'")}
        info = {c: (t, text) for c, t, text in db.execute("SELECT claim_id, claim_type, text FROM claim")}
        for cid in sorted(open_drift):
            ctype, text = info[cid]
            shared = any(re.search(rf"(?<![\w.]){re.escape(e)}(?![\w])", text) for e in docer[project])
            open_rows.append(dict(project=project, claim_id=cid, claim_type=TYPES[ctype],
                                  docer_element="yes" if shared else "no"))
        for element in docer[project]:
            pattern = re.compile(rf"(?<![\w.]){re.escape(element)}(?![\w])")
            hits = [(c, t) for c, t, text in claims if pattern.search(text)]
            if not hits:
                verdict = "not extracted as an instruction"
            elif any(c in open_drift for c, _ in hits):
                verdict = "flagged by ASTRAY (open drift)"
            else:
                states = {latest_status(db, c) for c, _ in hits}
                verdict = "extracted, valid" if "valid" in states else "extracted, " + sorted(states)[0]
            findings.append(dict(project=project, element=element, claim_types=" ".join(sorted({TYPES[t] for _, t in hits})),
                                 verdict=verdict))

    with open(HERE / "findings.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["project", "element", "claim_types", "verdict"])
        w.writeheader()
        w.writerows(findings)
    with open(HERE / "astray_open_drift.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["project", "claim_id", "claim_type", "docer_element"])
        w.writeheader()
        w.writerows(open_rows)

    ok = [p for p, e in log.items() if e["status"] == "ok"]
    v = Counter(r["verdict"] for r in findings)
    t = Counter(r["claim_type"] for r in open_rows)
    L = ["# ASTRAY on the DOCER dataset: laptop sample\n",
         f"Projects: {len(log)} run, {len(ok)} completed. Each was checked at the commit DOCER analysed.\n",
         "## DOCER's README findings, as seen by ASTRAY\n", "| Verdict | Findings |", "|---|---:|"]
    L += [f"| {k} | {n} |" for k, n in v.most_common()] + [f"| Total | {sum(v.values())} |", ""]
    L += ["## ASTRAY's open drift at DOCER's commit (code-caused, kept by triage)\n", "| Claim type | Claims |", "|---|---:|"]
    L += [f"| {k} | {n} |" for k, n in t.most_common()] + [f"| Total | {sum(t.values())} |", ""]
    L += ["## Per project\n", "| Project | DOCER findings | ASTRAY open drift | Run (s) |", "|---|---:|---:|---:|"]
    for p, e in log.items():
        L.append(f"| {p} | {len(docer[p])} | {sum(1 for r in open_rows if r['project'] == p)} | "
                 f"{e['seconds'] if e['status'] == 'ok' else e['status']} |")
    (HERE / "Comparison Results.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
