"""Recompute the RQ3 and RQ4 results from the text-free CSV files.

Usage:
    python verify_results.py
"""
import csv
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
HAND = HERE / "D-I - Analysis" / "Hand Check"
RQ4 = HERE / "D-I - Analysis" / "RQ4 Repair"
GROUPS = ["both", "proposed only", "DOCER-only claim", "DOCER-only item", "neither"]
TOOLS = {"ASTRAY": ["both", "proposed only"], "DOCER": ["both", "DOCER-only claim", "DOCER-only item"]}
MODELS = {"flash": "DeepSeek V4.1 Flash", "pro": "DeepSeek V4 Pro", "qwen": "Qwen2.5-Coder-7B"}


def rows(path):
    return list(csv.DictReader(open(path, newline="", encoding="utf-8")))


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in ca) / n / n
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def rq3():
    labels = rows(HAND / "Labels - Both Researchers (text-free).csv")
    print("RQ3 hand check")
    print(f"  items: {len(labels)}")
    print(f"  kappa, drift label: {kappa([r['label_researcher_1'] for r in labels], [r['label_researcher_2'] for r in labels]):.2f}")
    print(f"  kappa, cause:       {kappa([r['cause_researcher_1'] for r in labels], [r['cause_researcher_2'] for r in labels]):.2f}")
    pool = defaultdict(int)
    for r in rows(HAND / "Sample 150 - Pools and draws.csv"):
        pool[r["group"]] += int(r["pool"])
    items = rows(HAND / "rq3_items.csv")
    rate = {}
    for g in GROUPS:
        xs = [i["label"] == "Drift" for i in items if i["group"] == g]
        rate[g] = sum(xs) / len(xs)
    est = {g: pool[g] * rate[g] for g in GROUPS}
    total = sum(est.values())
    for tool, gs in TOOLS.items():
        tp = sum(est[g] for g in gs)
        p, r = tp / sum(pool[g] for g in gs), tp / total
        print(f"  {tool}: precision {p:.2f}, recall {r:.2f}, F1 {2 * p * r / (p + r):.2f} (weighted)")


def rq4():
    marks = {r["code"]: r for r in rows(RQ4 / "Marks - Both Researchers (text-free).csv")}
    answers = rows(RQ4 / "Repairs - Answers (text-free).csv")
    codes = sorted(marks)
    a = [marks[c]["mark_researcher_1"] for c in codes]
    b = [marks[c]["mark_researcher_2"] for c in codes]
    print("RQ4 repair")
    print(f"  marked edits: {len(codes)}; kappa before discussion: {kappa(a, b):.2f}")

    def correct(code, after):
        if not code:
            return False
        m = marks[code]
        if after and m["agreed_mark"]:
            return m["agreed_mark"] == "Correct"
        return m["mark_researcher_1"] == "Correct" and m["mark_researcher_2"] == "Correct"

    for after, name in [(False, "before discussion"), (True, "after discussion")]:
        print(f"  correct of 31, {name}:")
        for m, label in MODELS.items():
            parts = []
            for p in ["R1", "R2"]:
                n = sum(correct(x["code"], after) for x in answers if x["model"] == m and x["prompt"] == p)
                parts.append(f"{p} {n}")
            print(f"    {label}: {', '.join(parts)}")


if __name__ == "__main__":
    rq3()
    print()
    rq4()
