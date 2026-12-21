"""The 78 labelled ASTRAY warnings of the hand check and their drift events (step 37a)."""
import csv
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DB = ROOT / "B - Collection" / "database" / "study.db"
CLONES = ROOT / "B - Collection" / "clones"
ITEMS = ROOT / "D-I - Analysis" / "Hand Check" / "rq3_items.csv"


def warnings(db):
    """One dict per labelled ASTRAY warning: hand-check number, label and the D1 event that
    ASTRAY reported for the claim at the labelled commit; for the one "both" item whose
    labelled commit is DOCER's and not ASTRAY's, ASTRAY's own (first) commit is used."""
    out = []
    for r in csv.DictReader(open(ITEMS)):
        if r["group"] not in ("both", "proposed only"):
            continue
        mine = r["astray_positions"].split()       # ASTRAY can flag a claim at more than one commit
        at = r["position"] if r["position"] in mine else mine[0]
        rows = db.execute(
            "SELECT d.event_id, d.breaking_commit, p.name, p.url, p.clone_folder FROM drift_event d "
            "JOIN claim c USING (claim_id) JOIN repository p ON p.repo_id = c.repo_id "
            "JOIN commit_info b ON b.repo_id = c.repo_id AND b.sha = d.breaking_commit "
            "WHERE d.claim_id = ? AND d.detector = 'D1' AND d.triage = 'kept' AND d.cause = 'code drift' "
            "AND b.position = ?", (int(r["claim_id"]), int(at))).fetchall()
        if len(rows) != 1:
            raise SystemExit(f"Item {r['no']}: {len(rows)} events found.")
        event_id, commit, name, url, folder = rows[0]
        out.append({"no": int(r["no"]), "group": r["group"], "label": r["label"], "claim_type": r["claim_type"],
                    "event_id": event_id, "breaking_commit": commit, "repository": name, "url": url,
                    "clone_folder": folder})
    return out


if __name__ == "__main__":
    w = warnings(sqlite3.connect(DB))
    print(len(w), "warnings;", sum(x["label"] == "Drift" for x in w), "drift;",
          len({x["repository"] for x in w}), "repositories;", len({x["breaking_commit"] for x in w}), "commits")
