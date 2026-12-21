"""Step 31: RQ3 results from the agreed labels of the 150-item hand check.

Usage:
    python rq3_results.py

Reads the two label sheets, the sample key, the pool sizes and the claim verdicts, and writes
RQ3 Results.md and rq3_items.csv in this folder. Precision and recall are given unweighted
(the labelled items) and weighted by group size (each group's drift rate times its pool);
95% intervals: Wilson for unweighted shares, 1,000 bootstrap resamples by repository for
weighted figures (seed fixed). McNemar's exact test on paired claims: code names (type 3,
as in Deliverable 2) and code names with paths (types 3 and 4, as in the matching rule).
"""
import csv
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl

HERE = Path(__file__).parent
MATCHING = HERE.parent / "DOCER Run" / "Matching 2026-12-19"
GROUPS = ["both", "proposed only", "DOCER-only claim", "DOCER-only item", "neither"]
TOOLS = {"ASTRAY": ["both", "proposed only"], "DOCER": ["both", "DOCER-only claim", "DOCER-only item"]}


def sheet(path):
    ws = openpyxl.load_workbook(path)["Labels"]
    hdr = [c.value for c in ws[1]]
    return {int(r[0].value): dict(zip(hdr, [c.value for c in r])) for r in ws.iter_rows(min_row=2)}


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in ca) / n / n
    return po, (po - pe) / (1 - pe) if pe < 1 else 1.0


def ac1(a, b):
    n, cats = len(a), sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    pi = {k: (a.count(k) + b.count(k)) / (2 * n) for k in cats}
    pe = sum(p * (1 - p) for p in pi.values()) / (len(cats) - 1)
    return (po - pe) / (1 - pe)


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def estimates(items, pool):
    """Weighted figures from a list of labelled items."""
    rate = {}
    for g in GROUPS:
        xs = [i["drift"] for i in items if i["group"] == g]
        rate[g] = sum(xs) / len(xs) if xs else None
    if any(r is None for r in rate.values()):
        return None
    est = {g: pool[g] * rate[g] for g in GROUPS}
    total = sum(est.values())
    out = {}
    for tool, gs in TOOLS.items():
        tp = sum(est[g] for g in gs)
        p = tp / sum(pool[g] for g in gs)
        r = tp / total if total else float("nan")
        out[tool] = dict(precision=p, recall=r, f1=2 * p * r / (p + r) if p + r else 0.0)
    return out


def main():
    r1, r2 = sheet(HERE / "Labels - Researcher 1.xlsx"), sheet(HERE / "Labels - Researcher 2.xlsx")
    key = {int(r["no"]): r for r in csv.DictReader(open(HERE / "Sample 150 - Key (do not open before labelling).csv"))}
    pool = defaultdict(int)
    for r in csv.DictReader(open(HERE / "Sample 150 - Pools and draws.csv")):
        pool[r["group"]] += int(r["pool"])
    verdict = {r["claim_id"]: r for r in csv.DictReader(open(MATCHING / "claim_verdicts.csv"))}

    nos = sorted(key)
    la, lb = [r1[n]["label"] for n in nos], [r2[n]["label"] for n in nos]
    ca, cb = [r1[n]["cause"] for n in nos], [r2[n]["cause"] for n in nos]
    po_l, k_l = kappa(la, lb)
    po_c, k_c = kappa(ca, cb)
    disagree_label = [n for n in nos if r1[n]["label"] != r2[n]["label"]]
    disagree_cause = [n for n in nos if r1[n]["cause"] != r2[n]["cause"]]

    items = []
    for n in nos:
        k = key[n]
        agreed = r1[n]["label"] if r1[n]["label"] == r2[n]["label"] else None
        v = verdict.get(k["claim_id"], {})
        items.append(dict(no=n, group=k["group"], repository=k["repository"], claim_type=k["claim_type"],
                          claim_id=k["claim_id"], drift=agreed == "Drift", label=agreed or "unresolved",
                          position=int(k["position"]),
                          astray_positions=[int(p) for p in v.get("proposed_breaking_positions", "").split()],
                          docer_positions=[int(p) for p in v.get("docer_breaking_positions", "").split()],
                          astray=k["group"] in TOOLS["ASTRAY"], docer=k["group"] in TOOLS["DOCER"]))
    if disagree_label:
        raise SystemExit(f"Labels still differ on rows {disagree_label}; agree them first.")

    L = []
    L.append("# RQ3 results: detection compared with DOCER (step 31)\n")
    L.append(f"Hand check of 150 items from the 193 projects where DOCER finished; key 20261219.\n")
    L.append("## Agreement between the two researchers\n")
    L.append(f"- Drift / No drift: {po_l * 150:.0f} of 150 identical; Cohen's kappa {k_l:.2f}; Gwet's AC1 {ac1(la, lb):.2f}.")
    L.append(f"- Cause: {po_c * 150:.0f} of 150 identical; Cohen's kappa {k_c:.2f}. Rows with a different cause: "
             f"{', '.join(map(str, disagree_cause)) or 'none'} (none changes the drift label).\n")

    L.append("## Labels by group\n")
    L.append("| Group | Pool | Labelled | Drift | Share (95% Wilson) |")
    L.append("|---|---|---|---|---|")
    for g in GROUPS:
        xs = [i for i in items if i["group"] == g]
        k = sum(i["drift"] for i in xs)
        lo, hi = wilson(k, len(xs))
        L.append(f"| {g} | {pool[g]:,} | {len(xs)} | {k} | {k / len(xs):.2f} ({lo:.2f}–{hi:.2f}) |")
    L.append("")

    # bootstrap by repository
    rng = random.Random(20261219)
    by_repo = defaultdict(list)
    for i in items:
        by_repo[i["repository"]].append(i)
    repos = sorted(by_repo)
    boots = []
    while len(boots) < 1000:
        draw = [x for _ in repos for x in by_repo[rng.choice(repos)]]
        e = estimates(draw, pool)
        if e:
            boots.append(e)

    def ci(tool, m):
        xs = sorted(b[tool][m] for b in boots)
        return xs[24], xs[974]

    point = estimates(items, pool)
    L.append("## Precision, recall and F1\n")
    L.append("| Tool | Precision, labelled items (95% Wilson) | Precision, weighted (95% bootstrap) "
             "| Recall, weighted | F1, weighted |")
    L.append("|---|---|---|---|---|")
    for tool, gs in TOOLS.items():
        xs = [i for i in items if i["group"] in gs]
        k = sum(i["drift"] for i in xs)
        lo, hi = wilson(k, len(xs))
        p, r, f = point[tool]["precision"], point[tool]["recall"], point[tool]["f1"]
        (plo, phi), (rlo, rhi), (flo, fhi) = ci(tool, "precision"), ci(tool, "recall"), ci(tool, "f1")
        L.append(f"| {tool} | {k}/{len(xs)} = {k / len(xs):.2f} ({lo:.2f}–{hi:.2f}) | {p:.2f} ({plo:.2f}–{phi:.2f}) "
                 f"| {r:.2f} ({rlo:.2f}–{rhi:.2f}) | {f:.2f} ({flo:.2f}–{fhi:.2f}) |")
    nk = sum(i["drift"] for i in items if i["group"] == "neither")
    nlo, nhi = wilson(nk, 50)
    L.append("")
    L.append(f"Recall is measured against all drift found in the five groups. The \"neither\" group had {nk} drift "
             f"in 50 (95% Wilson upper bound {nhi:.3f}); at that bound the pool of {pool['neither']:,} would hold up "
             f"to {nhi * pool['neither']:.0f} missed drift events, so recall is an upper estimate. "
             f"The bootstrap cannot show this uncertainty, because every resample of the \"neither\" group has no drift.\n")
    if nk == 0:
        e = {g: pool[g] * (sum(i["drift"] for i in items if i["group"] == g) / sum(1 for i in items if i["group"] == g))
             for g in GROUPS}
        e["neither"] = nhi * pool["neither"]
        tot = sum(e.values())
        L.append("Recall if the \"neither\" group held drift at its upper bound: " + "; ".join(
            f"{t} {sum(e[g] for g in gs) / tot:.2f}" for t, gs in TOOLS.items()) + ".\n")

    L.append("## Breaking commit\n")
    rows = []
    for tool, key_pos in (("ASTRAY", "astray_positions"), ("DOCER", "docer_positions")):
        true = [i for i in items if i[tool.lower()] and i["drift"] and i["claim_id"]]
        right = sum(i["position"] in i[key_pos] for i in true)
        rows.append(f"- {tool}: names the confirmed breaking commit for {right} of {len(true)} confirmed drift claims.")
    L += rows
    diff = [i for i in items if i["group"] == "both" and set(i["astray_positions"]) != set(i["docer_positions"])]
    L.append(f"- Claims flagged by both tools with different commits: {len(diff)}. Each was labelled at the earlier "
             f"of the two commits; the item table lists them.")
    L.append("- For items flagged by one tool, the label was given at that tool's commit, so a \"Drift\" label "
             "confirms the commit by design; \"No drift\" rows whose note says the text was already wrong before "
             "the commit are attribution errors and are counted as false alarms.\n")

    L.append("## McNemar's exact test (paired claims; DOCER-only items excluded, they are not claims)\n")
    L.append("| Claims | n | ASTRAY right, DOCER wrong | DOCER right, ASTRAY wrong | Both right | Both wrong | p |")
    L.append("|---|---|---|---|---|---|---|")
    for label, types in (("Code names (type 3), as in Deliverable 2", {"3"}),
                         ("Code names and paths (types 3–4), as in the matching rule", {"3", "4"}),
                         ("Types 1–6", {"1", "2", "3", "4", "5", "6"})):
        xs = [i for i in items if i["claim_id"] and i["claim_type"] in types
              and verdict[i["claim_id"]]["docer_scope"] == "README.md"]
        a_ok = [i["astray"] == i["drift"] for i in xs]
        d_ok = [i["docer"] == i["drift"] for i in xs]
        b = sum(x and not y for x, y in zip(a_ok, d_ok))
        c = sum(y and not x for x, y in zip(a_ok, d_ok))
        both = sum(x and y for x, y in zip(a_ok, d_ok))
        L.append(f"| {label} | {len(xs)} | {b} | {c} | {both} | {len(xs) - b - c - both} | {mcnemar_exact(b, c):.3f} |")
    L.append("\nUnweighted, on the labelled claims. Few claims differ between the tools, so the test has little power.\n")

    L.append("## Added coverage: confirmed drift by claim type\n")
    L.append("| Claim type | ASTRAY flagged, drift | DOCER flagged, drift |")
    L.append("|---|---|---|")
    names = {"1": "1 install/build", "2": "2 command usage", "3": "3 code names", "4": "4 paths", "5": "5 versions",
             "6": "6 environment variables", "7": "7 links", "": "DOCER-only items (no claim)"}
    for t in ["1", "2", "3", "4", "5", "6", "7", ""]:
        a = [i for i in items if i["claim_type"] == t and i["astray"]]
        d = [i for i in items if i["claim_type"] == t and i["docer"]]
        L.append(f"| {names[t]} | {sum(i['drift'] for i in a)} of {len(a)} | {sum(i['drift'] for i in d)} of {len(d)} |")
    L.append("\nCounts on the labelled items, unweighted.\n")

    (HERE / "RQ3 Results.md").write_text("\n".join(L) + "\n")
    with open(HERE / "rq3_items.csv", "w", newline="") as f:
        cols = ["no", "group", "repository", "claim_type", "claim_id", "label", "position",
                "astray_positions", "docer_positions"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for i in items:
            w.writerow({c: (" ".join(map(str, i[c])) if isinstance(i[c], list) else i[c]) for c in cols})
    print("\n".join(L))


if __name__ == "__main__":
    main()
