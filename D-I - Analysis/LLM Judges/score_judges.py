"""Step 37a: scores the LLM judges against the hand-check labels.

Usage:
    python3 score_judges.py

D1 is ASTRAY as run (its 78 labelled warnings). D4 is D1 with the single-call judge J1, D5 is D1
with the agent judge J2: a warning is kept unless the majority of the three calls rejects it.
A warning on which the judge gave no usable decision is kept. Measures follow step 31 and the
READU comparison: precision on the labelled warnings with Wilson intervals; precision, recall
and F1 weighted by the sampling groups, with 1,000 bootstrap resamples by repository (seed
20261219); true drift lost; false alarms removed; McNemar's exact test of each judged detector
against D1 on the 150 items. Also: agreement of the three calls, tool calls, tokens and time.
Writes "Judge Results.md". Run files that do not exist yet are skipped.
"""
import csv
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "READU Run"))
from score_readu import HAND, load_items, mcnemar_exact, weighted, wilson  # noqa: E402

RUNS = [("J1", "qwen", "D4"), ("J1", "flash", "D4"), ("J1", "pro", "D4"), ("J2", "flash", "D5"), ("J2", "pro", "D5")]
NAMES = {"qwen": "Qwen2.5-Coder-7B", "flash": "DeepSeek V4.1 Flash", "pro": "DeepSeek V4 Pro"}


def main():
    pool = defaultdict(int)
    for r in csv.DictReader(open(HAND / "Sample 150 - Pools and draws.csv", encoding="utf-8")):
        pool[r["group"]] += int(r["pool"])
    items = load_items()
    runs = {}
    for kind, model, det in RUNS:
        path = HERE / f"{kind} - {model}.csv"
        if path.exists():
            rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
            runs[f"{det} {kind} {model}"] = rows
    flags = {"astray": "D1, ASTRAY"}
    for key, rows in runs.items():
        majority = {int(r["no"]): r["majority"] for r in rows}
        for i in items:
            i[key] = i["astray"] and majority.get(i["no"]) != "reject"
        flags[key] = f"{key.split()[0]}, {key.split()[1]} {NAMES[key.split()[2]]}"

    rng = random.Random(20261219)
    by_repo = defaultdict(list)
    for i in items:
        by_repo[i["repository"]].append(i)
    repos = sorted(by_repo)
    boots = []
    while len(boots) < 1000:
        draw = [x for _ in repos for x in by_repo[rng.choice(repos)]]
        e = {t: weighted(draw, pool, t) for t in flags}
        if all(e.values()):
            boots.append(e)

    def ci(t, m):
        v = sorted(b[t][m] for b in boots if not math.isnan(b[t][m]))
        return f"{v[int(0.025 * len(v))]:.2f}–{v[int(0.975 * len(v)) - 1]:.2f}"

    L = ["# LLM judges on the labelled ASTRAY warnings (step 37a)\n",
         "| Detector | Warnings | Drift kept | Drift lost | False alarms removed | Precision, labelled (95% Wilson) "
         "| Precision, weighted (95% bootstrap) | Recall, weighted | F1, weighted | McNemar against D1 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    base = [i for i in items if i["astray"]]
    for t, name in flags.items():
        fl = [i for i in items if i[t]]
        k = sum(i["drift"] for i in fl)
        lo, hi = wilson(k, len(fl))
        w = weighted(items, pool, t)
        lost = sum(i["drift"] for i in base) - k
        removed = sum(not i["drift"] for i in base) - (len(fl) - k)
        test = "–" if t == "astray" else f"{removed} vs {lost}, p = {mcnemar_exact(removed, lost):.3f}"
        L.append(f"| {name} | {len(fl)} | {k} | {lost} | {removed} | {k / len(fl):.2f} ({lo:.2f}–{hi:.2f}) | "
                 f"{w['precision']:.2f} ({ci(t, 'precision')}) | {w['recall']:.2f} ({ci(t, 'recall')}) | "
                 f"{w['f1']:.2f} ({ci(t, 'f1')}) | {test} |")
    L.append("\nMcNemar: false alarms the judge removed (judge right, D1 wrong) against drift it rejected "
             "(D1 right, judge wrong), on the 150 items.\n")

    L += ["## Calls, cost and agreement\n",
          "| Run | Warnings done | Three calls agree | No usable decision | Tool calls per run, mean | "
          "Input tokens | Output tokens | Seconds per call, median |", "|---|---|---|---|---|---|---|---|"]
    for key, rows in runs.items():
        per = defaultdict(list)
        for r in rows:
            per[r["no"]].append(r["decision"])
        agree = sum(len(set(v)) == 1 for v in per.values())
        none = sum(1 for r in rows if r["majority"] not in ("confirm", "reject"))
        calls = statistics.mean(int(r["calls"] or 0) for r in rows)
        tin = sum(int(r["prompt_tokens"] or 0) for r in rows)
        tout = sum(int(r["answer_tokens"] or 0) for r in rows)
        sec = statistics.median(float(r["seconds"] or 0) for r in rows)
        L.append(f"| {key} | {len(per)} of 78 | {agree} | {none // 3} | {calls:.1f} | {tin:,} | {tout:,} | {sec:.1f} |")

    L += ["", "## Decisions by claim type (drift kept / drift; false alarms removed / false alarms)\n"]
    types = sorted({i["claim_type"] for i in base})
    L += ["| Run | " + " | ".join(f"type {c}" for c in types) + " |", "|---" * (len(types) + 1) + "|"]
    for key in runs:
        cells = []
        for c in types:
            xs = [i for i in base if i["claim_type"] == c]
            d = [i for i in xs if i["drift"]]
            f = [i for i in xs if not i["drift"]]
            cells.append(f"{sum(i[key] for i in d)}/{len(d)}; {sum(not i[key] for i in f)}/{len(f)}")
        L.append(f"| {key} | " + " | ".join(cells) + " |")
    (HERE / "Judge Results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
