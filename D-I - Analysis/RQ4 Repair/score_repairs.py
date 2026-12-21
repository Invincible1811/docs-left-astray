"""Step 36: RQ4 scores from the two blind marking sheets and the key.

Usage:
    python3 score_repairs.py            (Anaconda Python: needs nltk with WordNet, openpyxl, scipy)

Inputs in this folder: "Marks - Researcher 1.xlsx", "Marks - Researcher 2.xlsx" (copies of the
marking sheet, each marked alone) and "Repairs - Key (open after marking).csv".
Before discussion: Cohen's kappa on the three marks and on correct versus not; a repair counts
as correct only if both researchers marked it correct. The rows that differ are written to
"Marks - Disagreements.xlsx" with an empty agreed_mark column; once it is filled after
discussion, running the script again adds the scores after discussion. Unsure counts as
incorrect. Answers without an edit (not enough information, no usable answer) are not marked
and count as not correct. Automatic scores, as in Lee et al. (2025): exact match, METEOR and
token F1 of the repaired lines against the developers' fix, with the unchanged outdated
lines as baseline. R1 is compared with R2 per model with McNemar's exact test on events.
"""
import csv
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
from nltk.translate.meteor_score import meteor_score

HERE = Path(__file__).parent
MODELS = ["flash", "pro", "qwen"]
NAMES = {"flash": "DeepSeek V4.1 Flash", "pro": "DeepSeek V4 Pro", "qwen": "Qwen2.5-Coder-7B"}


def marks(path):
    ws = openpyxl.load_workbook(path)["Marks"]
    hdr = [c.value for c in ws[1]]
    out = {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        row = dict(zip(hdr, r))
        out[row["code"]] = ((row.get("mark") or "").strip().capitalize(), row.get("failure_type") or "",
                            row.get("notes") or "")
    return out


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return po, ((po - pe) / (1 - pe) if pe < 1 else 1.0)


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def mcnemar_exact(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def tokens(text):
    return re.findall(r"[\w./#@:+=-]+|[^\s\w]", text)


def scores(candidate, reference):
    """Exact match, METEOR and token F1 of candidate lines against reference lines."""
    c, r = " ".join(candidate.split()), " ".join(reference.split())
    exact = float(c == r)
    ct, rt = tokens(c), tokens(r)
    if not ct and not rt:
        return exact, 1.0, 1.0
    if not ct or not rt:
        return exact, 0.0, 0.0
    common = sum((Counter(ct) & Counter(rt)).values())
    p, rec = common / len(ct), common / len(rt)
    f1 = 2 * p * rec / (p + rec) if common else 0.0
    return exact, meteor_score([rt], ct), f1


def repaired_block(k):
    """The developers' old block with the model's edit applied, or None if the edit lies outside it."""
    if not k["code"]:
        return k["developers_old"]
    if k["old"] and k["old"] in k["developers_old"]:
        return k["developers_old"].replace(k["old"], k["new"], 1)
    return None


def main():
    key = list(csv.DictReader(open(HERE / "Repairs - Key (open after marking).csv", encoding="utf-8")))
    m1, m2 = marks(HERE / "Marks - Researcher 1.xlsx"), marks(HERE / "Marks - Researcher 2.xlsx")
    codes = sorted(m1)
    missing = [c for c in codes if not m1[c][0] or not m2.get(c, ("",))[0]]
    if missing:
        raise SystemExit(f"Rows without a mark: {', '.join(missing)}")
    a, b = [m1[c][0] for c in codes], [m2[c][0] for c in codes]
    po3, k3 = kappa(a, b)
    bin_a, bin_b = [x == "Correct" for x in a], [x == "Correct" for x in b]
    po2, k2 = kappa(bin_a, bin_b)
    differ = [c for c in codes if m1[c][0] != m2[c][0]]

    agreed_path = HERE / "Marks - Disagreements.xlsx"
    agreed, lenient = {}, {}
    if agreed_path.exists():
        ws = openpyxl.load_workbook(agreed_path)["Disagreements"]
        hdr = [c.value for c in ws[1]]
        for r in ws.iter_rows(min_row=2, values_only=True):
            row = dict(zip(hdr, r))
            if row.get("agreed_mark"):
                agreed[row["code"]] = row["agreed_mark"].strip().capitalize()
                lenient[row["code"]] = (row.get("lenient_mark") or row["agreed_mark"]).strip().capitalize()
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Disagreements"
        ws.append(["code", "repository", "mark_researcher_1", "notes_researcher_1", "mark_researcher_2",
                   "notes_researcher_2", "agreed_mark", "reason"])
        sheet = openpyxl.load_workbook(HERE / "Marks - Researcher 1.xlsx")["Marks"]
        repo = {r[0]: r[1] for r in sheet.iter_rows(min_row=2, values_only=True)}
        for c in differ:
            ws.append([c, repo.get(c), m1[c][0], m1[c][2], m2[c][0], m2[c][2], "", ""])
        wb.save(agreed_path)

    def correct(code, after):
        if not code:
            return False
        if after == "lenient" and code in lenient:
            return lenient[code] == "Correct"
        if after and code in agreed:
            return agreed[code] == "Correct"
        return m1[code][0] == "Correct" and m2[code][0] == "Correct"

    L = ["# RQ4 results: repair (step 36)\n",
         f"{len(key)} answers (31 events × 2 prompts × 3 models); {len(codes)} different edits marked blind by both "
         "researchers. Unsure counts as incorrect; answers without an edit count as not correct.\n",
         "## Agreement before discussion\n",
         f"- Three marks (correct, incorrect, unsure): {po3 * len(codes):.0f} of {len(codes)} identical, "
         f"Cohen's kappa {k3:.2f}.",
         f"- Correct versus not: {po2 * len(codes):.0f} of {len(codes)} identical, Cohen's kappa {k2:.2f}.",
         f"- Rows that differ: {', '.join(differ) or 'none'}; written to {agreed_path.name} for discussion"
         + (f" ({len(agreed)} agreed so far)." if agreed else ".") + "\n"]

    after_ready = not differ or all(c in agreed for c in differ)
    phases = [("before discussion", False)] + ([("after discussion", True)] if after_ready and differ else [])
    if after_ready and differ and any(lenient[c] != agreed[c] for c in lenient):
        phases.append(("after discussion, lenient bound: rows still disputed counted correct", "lenient"))
    for title, after in phases:
        L.append(f"## Correct repairs per model and prompt ({title})\n")
        L.append("| Model | Prompt | Edits | No edit | Correct of 31 (95% Wilson) |")
        L.append("|---|---|---|---|---|")
        for m in MODELS:
            for p in ("R1", "R2"):
                xs = [k for k in key if k["model"] == m and k["prompt"] == p]
                k_ = sum(correct(k["code"], after) for k in xs)
                lo, hi = wilson(k_, len(xs))
                L.append(f"| {NAMES[m]} | {p} | {sum(bool(k['code']) for k in xs)} | "
                         f"{sum(not k['code'] for k in xs)} | {k_} ({100 * k_ / len(xs):.0f}%, "
                         f"{100 * lo:.0f}–{100 * hi:.0f}%) |")
        L.append("\nR1 against R2 on the same events (McNemar's exact test):\n")
        L.append("| Model | R1 only correct | R2 only correct | both | p |")
        L.append("|---|---|---|---|---|")
        for m in MODELS:
            by = defaultdict(dict)
            for k in key:
                if k["model"] == m:
                    by[k["event_id"]][k["prompt"]] = correct(k["code"], after)
            b_ = sum(v["R1"] and not v["R2"] for v in by.values())
            c_ = sum(v["R2"] and not v["R1"] for v in by.values())
            both = sum(v["R1"] and v["R2"] for v in by.values())
            L.append(f"| {NAMES[m]} | {b_} | {c_} | {both} | {mcnemar_exact(b_, c_):.3f} |")
        L.append("")

    fails = Counter()
    for c in codes:
        for f in (m1[c], m2[c]):
            if f[0] != "Correct" and f[1]:
                fails[f[1]] += 1
    L.append("## Failure types (both researchers' marks counted)\n")
    for f, n in fails.most_common():
        L.append(f"- {f}: {n}")
    L.append("")

    L.append("## Automatic scores against the developers' fix\n")
    L.append("| Model | Prompt | Exact match | METEOR | Token F1 |")
    L.append("|---|---|---|---|---|")
    outside = set()
    base = {}
    for k in key:
        base.setdefault(k["event_id"], scores(k["developers_old"], k["developers_new"]) if k["developers_old"] else None)
    for m in MODELS:
        for p in ("R1", "R2"):
            xs = [k for k in key if k["model"] == m and k["prompt"] == p and k["developers_old"]]
            vals = []
            for k in xs:
                cand = repaired_block(k)
                if cand is None:
                    outside.add((k["model"], k["prompt"], k["event_id"]))
                    cand = k["developers_old"]
                vals.append(scores(cand, k["developers_new"]))
            n = len(vals)
            L.append(f"| {NAMES[m]} | {p} | {sum(v[0] for v in vals) / n:.2f} | {sum(v[1] for v in vals) / n:.2f} "
                     f"| {sum(v[2] for v in vals) / n:.2f} |")
    bv = [v for v in base.values() if v]
    L.append(f"| Baseline: unchanged outdated lines | – | {sum(v[0] for v in bv) / len(bv):.2f} | "
             f"{sum(v[1] for v in bv) / len(bv):.2f} | {sum(v[2] for v in bv) / len(bv):.2f} |")
    L.append(f"\nLike for like, as in Lee et al. (2025): the block of README lines that the developers' fix "
             f"changed is compared before and after. Each model's edit is applied inside the developers' old block, "
             f"and the result is compared with the developers' new block; without an edit, the block stays as it "
             f"was (the baseline). {len(outside)} edits lie outside the developers' block and are scored as no "
             f"edit. A developers' fix can rewrite more than the instruction, months later, so a correct repair "
             f"can score low; the blind marks are the main result.\n")

    (HERE / "RQ4 Results.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
