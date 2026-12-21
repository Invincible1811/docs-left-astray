"""Step 32: score READU on the 150 hand-check items under the locked matching rule.

Usage:
    python3 score_readu.py

Reads READU's results in Output/ (one folder per commit, from run_readu.py), the label sheet
(README file, line and text of each item at its commit) and rq3_items.csv (group and agreed
label). Section numbers refer to "Matching Rule - READU to Claims.md".
  - A commit's alerts are the alerts of READU's final result (alert_judge.json, after the
    judge). A commit stopped by the commit filter, or whose result says there is no README bug,
    has no alerts (section 2). A commit without a finished pipeline.json, or whose judge reports
    a failure, is a READU failure (section 1).
  - Match L: an alert location in the item's README file whose line numbers include the item's
    line or the line next to it. Match T: the item's text (enclosing backticks and white space
    removed, at least four characters) in the alert's description, case-sensitive (section 3).
  - Precision, recall and F1 unweighted and weighted by the sampling groups as in step 31, with
    1,000 bootstrap resamples by repository (seed 20261219); McNemar's exact test against
    ASTRAY on the 150 items (section 4). Sensitivity: L alone; READU failures left out.
  - Alerts matching no item are counted by location (section 5).
Writes "READU Results.md" and readu_items.csv in this folder.
"""
import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl

HERE = Path(__file__).parent
HAND = HERE.parent / "Hand Check"
GROUPS = ["both", "proposed only", "DOCER-only claim", "DOCER-only item", "neither"]
ASTRAY = {"both", "proposed only"}
DONE = ("completed", "filtered_out", "no_checkers_enabled")


def norm(text):
    return str(text or "").strip().strip("`").strip()


def same_file(a, b):
    return str(a).lstrip("./").lstrip("/") == str(b).lstrip("./").lstrip("/")


def commit_result(folder):
    """('ok' | 'READU failure', alerts) for one commit folder."""
    runs = sorted(folder.rglob("pipeline.json"), key=lambda p: p.stat().st_mtime) if folder.exists() else []
    if not runs:
        return "READU failure", []
    payload = json.loads(runs[-1].read_text())
    st = payload.get("status")
    if st not in DONE:
        return "READU failure", []
    if st != "completed":
        return "ok", []
    out = ((payload.get("judge") or {}).get("out_data")) or {}
    if out.get("failure_category"):
        return "READU failure", []
    if not out.get("has_readme_bug"):
        return "ok", []
    return "ok", out.get("alerts") or []


def match(alert, item):
    """'L', 'T', 'L+T' or None."""
    loc = False
    for entry in alert.get("location") or []:
        name, lines = entry[0], entry[1] if len(entry) > 1 else []
        if same_file(name, item["readme"]) and item["line"] is not None and \
                any(abs(int(n) - item["line"]) <= 1 for n in lines or []):
            loc = True
    t = norm(item["text"])
    txt = len(t) >= 4 and t in (alert.get("description") or "")
    return "L+T" if loc and txt else "L" if loc else "T" if txt else None


def wilson(k, n, z=1.96):
    if not n:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def mcnemar_exact(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def weighted(items, pool, flag):
    """Weighted precision, recall and F1 of a flag over the sampling groups."""
    tp = fl = dr = 0.0
    for g in GROUPS:
        xs = [i for i in items if i["group"] == g]
        if not xs:
            return None
        n = len(xs)
        tp += pool[g] * sum(1 for i in xs if i[flag] and i["drift"]) / n
        fl += pool[g] * sum(1 for i in xs if i[flag]) / n
        dr += pool[g] * sum(1 for i in xs if i["drift"]) / n
    p = tp / fl if fl else float("nan")
    r = tp / dr if dr else float("nan")
    return dict(precision=p, recall=r, f1=2 * p * r / (p + r) if fl and tp else 0.0)


def load_items():
    ws = openpyxl.load_workbook(HAND / "Sample 150 - Label Sheet.xlsx", read_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    sheet = {int(r[0]): dict(zip(rows[0], r)) for r in rows[1:] if r[0] is not None}
    items = []
    for r in csv.DictReader(open(HAND / "rq3_items.csv", encoding="utf-8")):
        s = sheet[int(r["no"])]
        line = s["readme_line_at_commit"]
        items.append(dict(no=int(r["no"]), group=r["group"], repository=r["repository"],
                          claim_type=r["claim_type"], drift=r["label"] == "Drift", commit=s["commit"],
                          readme=s["readme"], line=int(line) if line not in (None, "") else None,
                          text=s["readme_text"], astray=r["group"] in ASTRAY))
    return items


def score(items, results, pool, sensitivity_lonly=False, drop_failures=False):
    xs = []
    for i in items:
        st, alerts = results[(i["repository"], i["commit"])]
        if drop_failures and st != "ok":
            continue
        kinds = [m for a in alerts if (m := match(a, i))]
        if sensitivity_lonly:
            kinds = [k for k in kinds if "L" in k]
        xs.append(dict(i, readu=bool(kinds), match=" ".join(sorted(set(kinds))), status=st))
    return xs


def main():
    pool = defaultdict(int)
    for r in csv.DictReader(open(HAND / "Sample 150 - Pools and draws.csv", encoding="utf-8")):
        pool[r["group"]] += int(r["pool"])
    items = load_items()
    results = {}
    for i in items:
        k = (i["repository"], i["commit"])
        if k not in results:
            results[k] = commit_result(HERE / "Output" / f"{k[0].replace('/', '__')}__{k[1][:12]}")
    fails = [k for k, v in results.items() if v[0] != "ok"]

    main_items = score(items, results, pool)
    L = ["# READU results (step 32)\n",
         f"{len(results)} commits run; READU failures: {len(fails)}"
         + (f" ({', '.join(f'{r} {c[:12]}' for r, c in fails)})" if fails else "") + ".\n",
         "## Labels flagged by READU, by group\n",
         "| Group | Labelled | Flagged by READU | Flagged and drift | Drift not flagged |",
         "|---|---|---|---|---|"]
    for g in GROUPS:
        xs = [i for i in main_items if i["group"] == g]
        L.append(f"| {g} | {len(xs)} | {sum(i['readu'] for i in xs)} | "
                 f"{sum(i['readu'] and i['drift'] for i in xs)} | {sum(i['drift'] and not i['readu'] for i in xs)} |")
    L.append("")

    def block(title, xs):
        out = [f"## {title}\n",
               "| Tool | Flagged | Drift | Precision, labelled (95% Wilson) | Precision, weighted (95% bootstrap) "
               "| Recall, weighted | F1, weighted |", "|---|---|---|---|---|---|---|"]
        rng = random.Random(20261219)
        by_repo = defaultdict(list)
        for i in xs:
            by_repo[i["repository"]].append(i)
        repos = sorted(by_repo)
        boots = []
        while len(boots) < 1000:
            draw = [x for _ in repos for x in by_repo[rng.choice(repos)]]
            e = {t: weighted(draw, pool, t) for t in ("astray", "readu")}
            if all(e.values()):
                boots.append(e)
        for t, name in (("readu", "READU"), ("astray", "ASTRAY")):
            fl = [i for i in xs if i[t]]
            k = sum(i["drift"] for i in fl)
            lo, hi = wilson(k, len(fl))
            w = weighted(xs, pool, t)

            def ci(m):
                v = sorted(b[t][m] for b in boots if not math.isnan(b[t][m]))
                return f"{v[int(0.025 * len(v))]:.2f}–{v[int(0.975 * len(v)) - 1]:.2f}" if v else "–"
            prec = f"{k / len(fl):.2f} ({lo:.2f}–{hi:.2f})" if fl else "–"
            out.append(f"| {name} | {len(fl)} | {k} | {prec} | {w['precision']:.2f} ({ci('precision')}) | "
                       f"{w['recall']:.2f} ({ci('recall')}) | {w['f1']:.2f} ({ci('f1')}) |")
        b = sum(1 for i in xs if (i["astray"] == i["drift"]) and (i["readu"] != i["drift"]))
        c = sum(1 for i in xs if (i["readu"] == i["drift"]) and (i["astray"] != i["drift"]))
        out.append(f"\nMcNemar's exact test on {len(xs)} items: ASTRAY right and READU wrong {b}, READU right and "
                   f"ASTRAY wrong {c}, p = {mcnemar_exact(b, c):.3f}.\n")
        return out

    L += block("Main result (matches L and T)", main_items)
    L += block("Sensitivity: location matches (L) only", score(items, results, pool, sensitivity_lonly=True))
    if fails:
        L += block("Sensitivity: READU failures left out", score(items, results, pool, drop_failures=True))

    L.append("## Match rules used\n")
    L.append(", ".join(f"{k} {v}" for k, v in Counter(i["match"] for i in main_items if i["match"]).most_common())
             or "none")
    L.append("")

    # section 5: alerts matching no item
    unmatched = Counter()
    total = 0
    for (repo, sha), (st, alerts) in results.items():
        its = [i for i in items if i["repository"] == repo and i["commit"] == sha]
        for a in alerts:
            total += 1
            if not any(match(a, i) for i in its):
                files = {e[0] for e in a.get("location") or []}
                unmatched["in a root README.md" if any(same_file(f, "README.md") for f in files)
                          else "in other files only"] += 1
    L.append("## READU alerts that match no item\n")
    L.append(f"{sum(unmatched.values())} of {total} alerts: " +
             ", ".join(f"{k} {v}" for k, v in unmatched.items()) + ". Not labelled (rule section 5).\n")

    (HERE / "READU Results.md").write_text("\n".join(L) + "\n")
    with open(HERE / "readu_items.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["no", "group", "repository", "commit", "claim_type", "drift", "astray", "readu", "match", "status"])
        for i in main_items:
            w.writerow([i["no"], i["group"], i["repository"], i["commit"], i["claim_type"], i["drift"],
                        i["astray"], i["readu"], i["match"], i["status"]])
    print("\n".join(L))


if __name__ == "__main__":
    main()
