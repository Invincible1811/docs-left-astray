"""Step 29: draws the 150 items for the blind hand check from the matching results.

Usage:
    python draw_sample.py DATABASE MATCHING_FOLDER OUTPUT_FOLDER

Groups and sizes (whole group "both"; the others spread across claim types in proportion):
    both 56 (all), proposed only 22, DOCER-only claims 11, DOCER-only items 11, neither 50.
"neither" is drawn from internal claims whose evidence file changed after the claim appeared;
the commit to check is one of those evidence changes. Order is fixed by SHA-256 of KEY + id.
Writes the key (groups, pool sizes) and one blind label sheet per researcher.
"""
import csv
import hashlib
import re
import sqlite3
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

KEY = "20261219"
SIZES = {"both": None, "proposed only": 22, "DOCER-only claim": 11, "DOCER-only item": 11, "neither": 50}


def rank(*parts):
    return hashlib.sha256((KEY + ":" + ":".join(map(str, parts))).encode()).hexdigest()


def proportional(pool, n, group_of):
    """Largest-remainder allocation of n across groups, then the first items by rank in each group."""
    groups = defaultdict(list)
    for item in pool:
        groups[group_of(item)].append(item)
    total = len(pool)
    quota = {g: n * len(v) / total for g, v in groups.items()}
    take = {g: int(q) for g, q in quota.items()}
    for g in sorted(groups, key=lambda g: (-(quota[g] - take[g]), str(g)))[:n - sum(take.values())]:
        take[g] += 1
    chosen = []
    for g, items in groups.items():
        chosen += sorted(items, key=lambda i: rank(i["id"]))[:take[g]]
    return chosen, {g: (len(v), take[g]) for g, v in groups.items()}


def locate(repository, readme_commit, element):
    """Line number and heading path of the first README.md line that contains the element."""
    url = f"https://raw.githubusercontent.com/{repository}/{readme_commit}/README.md"
    text = urllib.request.urlopen(url, timeout=30).read().decode("utf-8", "replace").splitlines()
    heads = []
    for n, l in enumerate(text, 1):
        m = re.match(r"^(#{1,6})\s+(.*)", l)
        if m:
            heads = [h for h in heads if h[0] < len(m.group(1))] + [(len(m.group(1)), m.group(2).strip())]
        if element in l:
            return n, " > ".join(h[1] for h in heads)
    return "", ""


LABELS = ["Drift", "No drift", "Cannot tell"]
CAUSES = ["removed", "renamed or moved", "changed", "FA1 historical mention", "FA2 example or placeholder",
          "FA3 generated or user-created file", "FA4 outside the repository", "FA5 evidence still exists",
          "FA6 parsing error", "FA7 other (describe)"]
GUIDE = [
    "Blind hand check, study set (step 30). Label alone; do not look at the other researcher's sheet.",
    "Each row is a README text at one commit c. Question: did commit c make this README text wrong?",
    "Drift: the text was a valid instruction at c-1 (readme_before_url), became wrong at c because of the "
    "change in c (commit_url), and a reader following it would fail or be misled.",
    "No drift: the text is not an instruction (FA1-FA4, FA6), or it was still right at c (FA5), or it was "
    "already wrong before c, or the same commit corrected the README.",
    "Cannot tell: only when the commit or files cannot be opened; say why in the notes.",
    "Cause: for Drift choose removed, renamed or moved, or changed; for No drift choose the FA pattern. "
    "Notes: one sentence with the reason and the files, lines and commits checked.",
    "Rows do not show which tool, if any, flagged the text. Follow the annotation guide "
    "(C - Tool/Annotation Guide/Manual README Drift Check.pdf), steps 1 to 4 and 6.",
]


def label_sheet(rows, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws = wb.active
    ws.title = "Labels"
    cols = list(rows[0])
    ws.append(cols)
    for r in rows:
        ws.append([r[c] for c in cols])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    widths = dict(no=5, repository=28, readme=12, section=30, readme_text=40, readme_line_at_commit=8, commit=12,
                  commit_url=18, readme_before_url=18, readme_after_url=18, label=14, cause=24, notes=50)
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = widths.get(c, 15)
    for col, values in (("label", LABELS), ("cause", CAUSES)):
        letter = ws.cell(1, cols.index(col) + 1).column_letter
        dv = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{letter}2:{letter}{len(rows) + 1}")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(cell.value, str) and cell.value.startswith("https://"):
                cell.hyperlink = cell.value
    ws.freeze_panes = "B2"
    g = wb.create_sheet("How to label")
    g.column_dimensions["A"].width = 120
    for line in GUIDE:
        g.append([line])
        g.cell(g.max_row, 1).alignment = Alignment(wrap_text=True)
    wb.save(path)


def main(db_path, matching, out):
    matching, out = Path(matching), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path)
    pos = {(r, s): p for r, s, p in db.execute("SELECT repo_id, sha, position FROM commit_info")}
    sha_at = {(r, p): s for (r, s), p in pos.items()}
    repo_id = dict(db.execute("SELECT name, repo_id FROM repository"))
    claim = {r[0]: r for r in db.execute(
        "SELECT claim_id, repo_id, claim_type, text, readme_path, readme_section, first_seen_commit, scope, readme_line FROM claim")}
    lines = defaultdict(list)          # claim -> [(position, line)]
    evid = defaultdict(list)           # claim -> evidence-change commits after first appearance
    for cid, rid, sha, line, trig, first in db.execute(
            "SELECT k.claim_id, c.repo_id, k.commit_sha, k.readme_line, k.trigger, c.first_seen_commit "
            "FROM check_result k JOIN claim c USING(claim_id)"):
        lines[cid].append((pos[(rid, sha)], line))
        if trig in ("evidence", "both") and sha != first:
            evid[cid].append(pos[(rid, sha)])
    d1 = defaultdict(list)
    for cid, rid, sha in db.execute(
            "SELECT d.claim_id, c.repo_id, d.breaking_commit FROM drift_event d JOIN claim c USING(claim_id) "
            "WHERE d.detector='D1' AND d.triage='kept' AND d.cause='code drift'"):
        d1[cid].append(pos[(rid, sha)])

    verdicts = list(csv.DictReader(open(matching / "claim_verdicts.csv")))
    pools = defaultdict(list)
    for v in verdicts:
        cid = int(v["claim_id"])
        item = dict(id=f"C{cid}", claim_id=cid, repository=v["repository"], claim_type=v["claim_type"])
        docer = [int(p) for p in v["docer_breaking_positions"].split()]
        if v["stratum"] == "both":
            item["position"], item["commit_from"] = min(min(d1[cid]), min(docer)), "earlier of the two tools"
            pools["both"].append(item)
        elif v["stratum"] == "proposed only":
            item["position"], item["commit_from"] = min(d1[cid]), "tool"
            pools["proposed only"].append(item)
        elif v["stratum"] == "DOCER only":
            item["position"], item["commit_from"] = min(docer), "tool"
            pools["DOCER-only claim"].append(item)
        elif evid[cid] and claim[cid][7] == "internal":
            item["position"] = sorted(evid[cid], key=lambda p: rank(cid, p))[0]
            item["commit_from"] = "evidence change"
            pools["neither"].append(item)
    for w in csv.DictReader(open(matching / "docer_only_items.csv")):
        pools["DOCER-only item"].append(dict(
            id=f"D:{w['repository']}:{w['element']}", claim_id="", repository=w["repository"], claim_type="",
            element=w["element"], position=int(w["first_breaking_position"]), readme_commit=w["readme_commit"],
            commit_from="tool"))

    sample, key_rows = [], []
    for group, n in SIZES.items():
        pool = pools[group]
        if n is None:
            chosen, alloc = pool, {"all": (len(pool), len(pool))}
        elif group == "DOCER-only item":
            chosen, alloc = sorted(pool, key=lambda i: rank(i["id"]))[:n], {"all": (len(pool), n)}
        else:
            chosen, alloc = proportional(pool, n, lambda i: i["claim_type"])
        for g, (size, taken) in sorted(alloc.items(), key=lambda x: str(x[0])):
            key_rows.append(dict(group=group, claim_type=g, pool=size, drawn=taken))
        for i in chosen:
            i["group"] = group
        sample += chosen

    sample.sort(key=lambda i: rank("order", i["id"]))
    rows, key = [], []
    for no, i in enumerate(sample, 1):
        rid = repo_id[i["repository"]]
        c, parent = sha_at[(rid, i["position"])], sha_at.get((rid, i["position"] - 1), "")
        if i["claim_id"]:
            cl = claim[i["claim_id"]]
            text, path, section = cl[3], cl[4], cl[5]
            seen = sorted(lines[i["claim_id"]]) or [(0, cl[8])]   # no stored check: line at first appearance
            line = max((p for p in seen if p[0] <= i["position"]), default=seen[0])[1]
            line_before = max((p for p in seen if p[0] <= i["position"] - 1), default=seen[0])[1]
        else:   # rule section 5: first line of README.md containing the element at the breaking revision
            text, path, line_before = i["element"], "README.md", ""
            line, section = locate(i["repository"], i["readme_commit"], text)
        url = f"https://github.com/{i['repository']}"
        rows.append(dict(
            no=no, repository=i["repository"], readme=path, section=section, readme_text=text,
            readme_line_at_commit=line, commit=c,
            commit_url=f"{url}/commit/{c}",
            readme_before_url=f"{url}/blob/{parent}/{path}" + (f"#L{line_before}" if line_before else ""),
            readme_after_url=f"{url}/blob/{c}/{path}" + (f"#L{line}" if line else ""),
            label="", cause="", notes=""))
        key.append(dict(no=no, item=i["id"], group=i["group"], claim_id=i["claim_id"], claim_type=i["claim_type"],
                        repository=i["repository"], commit=c, position=i["position"], commit_from=i["commit_from"],
                        readme_commit_for_item=i.get("readme_commit", "")))

    with open(out / "Sample 150 - Key (do not open before labelling).csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(key[0])); w.writeheader(); w.writerows(key)
    with open(out / "Sample 150 - Pools and draws.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(key_rows[0])); w.writeheader(); w.writerows(key_rows)
    label_sheet(rows, out / "Sample 150 - Label Sheet.xlsx")   # each researcher labels an own copy
    print(f"{len(rows)} items")
    for r in key_rows:
        print(r)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
