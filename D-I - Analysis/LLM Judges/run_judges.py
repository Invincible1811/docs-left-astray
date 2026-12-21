"""Step 37a: the two locked LLM judges on the 78 labelled ASTRAY warnings of the hand check.

Usage:
    python3 run_judges.py show NO            print the J1 messages for hand-check item NO (no model call)
    python3 run_judges.py J1 qwen|flash|pro  single-call judge, prompt version 2
    python3 run_judges.py J2 flash|pro       agent judge
    python3 run_judges.py all                the five runs in turn: J1 qwen, J1 flash, J1 pro, J2 flash, J2 pro

Each warning is judged three times and the decision is the majority, as locked. The locked tool
(C - Tool/readme_drift, version 1.2) builds the messages, calls the models and runs the agent;
nothing in it is changed. The researchers' labels are never sent to a model; they are only
written next to the answers. Answers go to "<judge> - <model>.csv" (one row per call) and, for J2,
every step to "<judge> - <model> steps.jsonl". A stopped run continues after the last warning.
"""
import csv
import hashlib
import json
import sqlite3
import sys
from collections import Counter

from judge_events import DB, HERE, ROOT, warnings

sys.path.insert(0, str(ROOT / "C - Tool"))
from readme_drift import agent, judge, repository  # noqa: E402

TIMES = 3
PROMPT = 2
RUNS = [("J1", "qwen"), ("J1", "flash"), ("J1", "pro"), ("J2", "flash"), ("J2", "pro")]
FIELDS = ["readme_meaning", "readme_status", "change_effect", "decision"]


def prompt_id(kind):
    name = judge.PROMPTS[PROMPT] if kind == "J1" else agent.PROMPT
    return hashlib.sha256((judge.PROMPT_FOLDER / name).read_bytes()).hexdigest()[:12]


def run(kind, model, db, items):
    path = HERE / f"{kind} - {model}.csv"
    steps_path = HERE / f"{kind} - {model} steps.jsonl"
    pid = prompt_id(kind)
    saved = list(csv.DictReader(open(path, newline="", encoding="utf-8"))) if path.exists() else []
    if saved and any(r["prompt_id"] != pid for r in saved):
        sys.exit(f"{path.name} was made with another prompt version. Move it away first.")
    done = {r["no"] for r in saved}
    system, template = judge.prompt_parts(PROMPT)
    print(f"{kind} {model}: {len(items)} warnings, {len(done)} already done", flush=True)
    with open(path, "a", newline="", encoding="utf-8") as f, open(steps_path, "a", encoding="utf-8") as log:
        out = csv.writer(f)
        if not saved:
            out.writerow(["no", "group", "repository", "event_id", "label", "majority", "call", *FIELDS,
                          "calls", "prompt_tokens", "answer_tokens", "seconds", "served_by", "model", "prompt_id"])
        for i, w in enumerate(items, 1):
            if str(w["no"]) in done:
                continue
            repo = repository.load(name=w["repository"])[0]
            answers = []
            for _ in range(TIMES):
                if kind == "J1":
                    a = judge.ask(system, judge.fill(template, judge.evidence(db, repo, w["event_id"])),
                                  model, PROMPT)
                    a["calls"] = 0
                else:
                    a = agent.investigate(db, repo, w["event_id"], model)
                    steps = a.pop("steps")
                    a["calls"] = len(steps)
                    log.write(json.dumps({"no": w["no"], "call": len(answers) + 1, "steps": steps}) + "\n")
                answers.append(a)
            majority = Counter(a["decision"] for a in answers).most_common(1)[0][0]
            for n, a in enumerate(answers, 1):
                out.writerow([w["no"], w["group"], w["repository"], w["event_id"], w["label"], majority, n,
                              *[a.get(k, "") for k in FIELDS], a["calls"], a.get("prompt_tokens", ""),
                              a.get("answer_tokens", ""), a.get("seconds", ""), a.get("served_by", ""),
                              judge.MODELS[model], pid])
            f.flush()
            log.flush()
            print(f"{kind} {model}  {i} of {len(items)}  item {w['no']}  {majority}  (label {w['label']})", flush=True)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    db = sqlite3.connect(DB)
    items = warnings(db)
    if sys.argv[1] == "show":
        w = next(x for x in items if x["no"] == int(sys.argv[2]))
        system, template = judge.prompt_parts(PROMPT)
        repo = repository.load(name=w["repository"])[0]
        print(f"--- system ---\n{system}\n\n--- user ---\n{judge.fill(template, judge.evidence(db, repo, w['event_id']))}")
        return
    runs = RUNS if sys.argv[1] == "all" else [(sys.argv[1], sys.argv[2])]
    for kind, model in runs:
        if (kind, model) not in RUNS:
            sys.exit(f"Not a locked run: {kind} {model}")
        run(kind, model, db, items)
    print("Finished. Next: python3 score_judges.py")


if __name__ == "__main__":
    main()
