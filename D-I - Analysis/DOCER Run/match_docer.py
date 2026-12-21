"""Applies the locked matching rule (Matching Rule - DOCER to Claims.md) to DOCER's results.

Usage:
    python match_docer.py DATABASE RESULTS_FOLDER OUTPUT_FOLDER

RESULTS_FOLDER is the unpacked DOCER package: study_list.tsv and results/<folder>/
with run_record.txt, all_revisions.csv and the report <owner>_<name>_all.csv.
Only the standard library is used. Section numbers refer to the rule.
"""
import csv
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

csv.field_size_limit(sys.maxsize)
README = "README.md"


def norm(text):
    """Section 2: remove enclosing backticks and leading and trailing white space."""
    t = text.strip()
    while len(t) >= 2 and t[0] == "`" and t[-1] == "`":
        t = t[1:-1].strip()
    return t


def run_status(folder):
    """finished (report or none), or not finished, from run_record.txt."""
    record = folder / "run_record.txt"
    if not record.exists():
        return "not finished", False
    lines = record.read_text(errors="replace").splitlines()
    if not any(l.startswith("finished=") for l in lines):
        failed = [l for l in lines if l.startswith("result=failed")]
        return ("failed" if failed else "not finished"), False
    return "finished", any(l == "report=yes" for l in lines)


def docer_warnings(report_path):
    """Section 1: one warning per unbroken run of zero revisions after an earlier
    positive count, while README.md mentions the element. Yields (element, rev_id)."""
    with open(report_path, newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        header = next(reader)
        rev_cols = [(i, int(h[4:])) for i, h in enumerate(header) if h.startswith("rev_") and h[4:].isdigit()]
        rev_cols.sort(key=lambda x: x[1])
        i_el, i_type, i_name = header.index("code_element"), header.index("page_type"), header.index("page_name")
        for row in reader:
            if row[i_type] != "repo" or row[i_name] != README:
                continue
            seen_positive, in_run = False, False
            for i, rev in rev_cols:
                cell = row[i].strip()
                if cell in ("-", ".", ""):
                    in_run = False
                    continue
                n = float(cell)
                if n > 0:
                    seen_positive, in_run = True, False
                elif seen_positive and not in_run:
                    in_run = True
                    yield row[i_el], rev


def match_repository(db, repo, folder):
    """Returns (claim rows, warning rows, docer-only rows) for one finished repository."""
    repo_id, name = repo
    pos = dict(db.execute("SELECT sha, position FROM commit_info WHERE repo_id=?", (repo_id,)))
    sha_at = {p: s for s, p in pos.items()}

    claims = {}
    for cid, ctype, kind, text, path, first, last in db.execute(
            "SELECT claim_id, claim_type, piece_kind, text, readme_path, first_seen_commit, last_seen_commit "
            "FROM claim WHERE repo_id=?", (repo_id,)):
        claims[cid] = dict(claim_id=cid, claim_type=ctype, piece_kind=kind, text=text, path=path,
                           first=pos[first], last=pos[last] if last else max(sha_at))
    events = defaultdict(lambda: {"D1": [], "D3": []})
    for cid, det, sha in db.execute(
            "SELECT d.claim_id, d.detector, d.breaking_commit FROM drift_event d JOIN claim c USING(claim_id) "
            "WHERE c.repo_id=? AND d.detector IN ('D1','D3') AND d.triage='kept' AND d.cause='code drift'",
            (repo_id,)):
        events[cid][det].append(pos[sha])

    # Section 2 indexes, only claims in README.md (section 3, same file)
    exact, token = defaultdict(set), defaultdict(set)
    for c in claims.values():
        if c["path"] != README:
            continue
        t = norm(c["text"])
        exact[t].add(c["claim_id"])
        for tok in t.split():
            token[tok].add(c["claim_id"])

    # all_revisions.csv: rev_id -> rev_SHA and README commit (doc_SHA), for README.md (page 0)
    revs = {}
    rev_file = folder / "all_revisions.csv"
    if rev_file.exists():
        with open(rev_file, newline="") as f:
            for r in csv.DictReader(f):
                if r["page_id"] == "0":
                    revs[int(r["rev_id"])] = (r["rev_SHA"], r["doc_SHA"])

    report = folder / (name.replace("/", "_") + "_all.csv")
    hits = defaultdict(list)          # claim_id -> [(element, rule, position)]
    warning_rows, unmatched = [], defaultdict(list)
    if report.exists():
        for element, rev in docer_warnings(report):
            sha, doc_sha = revs[rev]
            if sha_at.get(rev) != sha:
                raise SystemExit(f"{name}: DOCER revision {rev} is {sha}, database has {sha_at.get(rev)}")
            e = norm(element)
            m1 = exact.get(e, set())
            m2 = token.get(e, set()) - m1
            applied = []
            for rule, ids in (("M1", m1), ("M2", m2)):
                for cid in sorted(ids):
                    c = claims[cid]
                    if c["first"] <= rev <= c["last"]:       # section 3, same period
                        hits[cid].append((element, rule, rev))
                        applied.append(f"{cid}:{rule}")
            warning_rows.append(dict(repository=name, element=element, breaking_position=rev, breaking_commit=sha,
                                     readme_commit=doc_sha, text_matches=len(m1) + len(m2),
                                     applies_to=" ".join(applied)))
            if not applied:
                unmatched[element].append((rev, sha, doc_sha))

    claim_rows = []
    for c in claims.values():
        d1, d3, h = events[c["claim_id"]]["D1"], events[c["claim_id"]]["D3"], hits.get(c["claim_id"], [])
        h1 = [x for x in h if x[1] == "M1"]
        proposed, docer, docer_m1 = bool(d1), bool(h), bool(h1)
        agree, dist = "", ""
        if proposed and docer:                                   # section 6
            dist = min(abs(a - b[2]) for a in d1 for b in h)
            agree = "same commit" if dist == 0 else "different commit"
        claim_rows.append(dict(
            repository=name, claim_id=c["claim_id"], claim_type=c["claim_type"], piece_kind=c["piece_kind"],
            set_A=int(1 <= c["claim_type"] <= 6), set_B=int(c["claim_type"] in (3, 4)),
            docer_scope="README.md" if c["path"] == README else "outside DOCER's scope",
            proposed_flag=int(proposed), d3_flag=int(bool(d3)), docer_flag=int(docer), docer_flag_m1=int(docer_m1),
            stratum=stratum(proposed, docer), stratum_m1=stratum(proposed, docer_m1),
            docer_elements=json.dumps(sorted({(x[0], x[1]) for x in h})) if h else "",
            docer_breaking_positions=" ".join(str(p) for p in sorted({x[2] for x in h})),
            proposed_breaking_positions=" ".join(str(p) for p in sorted(d1)),
            commit_agreement=agree, commit_distance=dist))

    only_rows = [dict(repository=name, element=el, warnings=len(w), first_breaking_position=w[0][0],
                      first_breaking_commit=w[0][1], readme_commit=w[0][2],
                      all_breaking_positions=" ".join(str(x[0]) for x in w))
                 for el, w in sorted(unmatched.items())]                       # section 5
    return claim_rows, warning_rows, only_rows


def stratum(proposed, docer):
    return {(True, False): "proposed only", (False, True): "DOCER only",
            (True, True): "both", (False, False): "neither"}[(proposed, docer)]


def write(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main(db_path, results, out):
    results, out = Path(results), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path)
    repos = dict(db.execute("SELECT name, repo_id FROM repository WHERE sample_set='study'"))
    claims, warnings, only, status = [], [], [], []
    with open(results / "study_list.tsv", newline="") as f:
        for name, folder, sha in csv.reader(f, delimiter="\t"):
            st, has_report = run_status(results / "results" / folder)
            status.append(dict(repository=name, docer_run=st, docer_report="yes" if has_report else "none"))
            if st != "finished":
                continue
            c, w, o = match_repository(db, (repos[name], name), results / "results" / folder)
            claims += c; warnings += w; only += o

    write(out / "project_status.csv", status, ["repository", "docer_run", "docer_report"])
    if claims:
        write(out / "claim_verdicts.csv", claims, list(claims[0]))
    write(out / "docer_warnings.csv", warnings, ["repository", "element", "breaking_position", "breaking_commit",
                                                 "readme_commit", "text_matches", "applies_to"])
    write(out / "docer_only_items.csv", only, ["repository", "element", "warnings", "first_breaking_position",
                                               "first_breaking_commit", "readme_commit", "all_breaking_positions"])

    lines = [f"Projects: {len(status)}; DOCER finished: {sum(s['docer_run'] == 'finished' for s in status)}; "
             f"with a report: {sum(s['docer_report'] == 'yes' for s in status)}",
             f"DOCER warnings: {len(warnings)}; matched to a claim: {sum(bool(w['applies_to']) for w in warnings)}; "
             f"DOCER-only items (no claim): {len(only)}", ""]
    for label, key in (("A (types 1-6)", "set_A"), ("B (types 3-4)", "set_B")):
        for scope in ("all claims", "README.md only"):
            rows = [c for c in claims if c[key] and (scope == "all claims" or c["docer_scope"] == README)]
            for col in ("stratum", "stratum_m1"):
                n = {s: sum(r[col] == s for r in rows) for s in ("proposed only", "DOCER only", "both", "neither")}
                lines.append(f"Set {label}, {scope}, {'M1+M2' if col == 'stratum' else 'M1 only'}: {len(rows)} claims; "
                             + "; ".join(f"{k} {v}" for k, v in n.items()))
    (out / "summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
