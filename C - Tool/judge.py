"""Run the LLM judge on the labelled development warnings.

    python judge.py --row 23           ask the model about one warning and print its answer
    python judge.py --row 23 --show    print the messages sent to the model as well
    python judge.py --all              ask about every labelled warning and save every answer in
                                       Judge Results - Development/
    python judge.py --row 25 --agent   let the agent (J2) investigate one warning and print its steps
    python judge.py --all --agent      let the agent investigate every labelled warning; saves the
                                       answers (J2 - model.csv) and every step (J2 - model steps.jsonl).
                                       If it stops, the same command continues after the last warning.
Options: --model qwen, flash or pro; --prompt 1 or 2; --times n, the number of separate
calls per warning (the decision is the majority).
The labels are used only for the comparison; they are never sent to the model.
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from readme_drift import agent, judge, repository, storage  # noqa: E402

SHEET = HERE / "Labels - Development" / "Review - Development Warnings - Final.csv"
RESULTS = HERE / "Judge Results - Development"
EXPECTED = {"True drift": "confirm", "False alarm": "reject"}

parser = argparse.ArgumentParser(description="LLM judge")
group = parser.add_mutually_exclusive_group(required=True)
group.add_argument("--row", type=int, help="row number in the final labelling sheet")
group.add_argument("--all", action="store_true", help="every labelled warning")
parser.add_argument("--show", action="store_true", help="print the messages sent to the model")
parser.add_argument("--agent", action="store_true", help="use the agent (J2)")
parser.add_argument("--model", choices=judge.MODELS, default="flash")
parser.add_argument("--prompt", type=int, choices=judge.PROMPTS, default=2)
parser.add_argument("--times", type=int, choices=[1, 3, 5], default=3)
args = parser.parse_args()

with open(SHEET, newline="", encoding="utf-8") as f:
    rows = [r for r in csv.DictReader(f) if args.all or int(r["no"]) == args.row]
db = storage.connect()
system, template = judge.prompt_parts(args.prompt)


def event(row):
    """(repository, event number) of one row of the sheet. Event numbers change when the
    detector is run again, so the event is found by its repository, kind, text and breaking commit."""
    repo = repository.load(name=row["repository"])[0]
    event_id = db.execute(
        "SELECT MIN(event_id) FROM drift_event JOIN claim USING (claim_id) WHERE detector = 'D1' "
        "AND repo_id = ? AND claim_type = ? AND TRIM(text) = ? AND breaking_commit = ?",
        (repo.repo_id, int(row["kind"][0]), row["instruction"].strip(),
         row["breaking_commit_url"].rsplit("/", 1)[1])).fetchone()[0]
    return repo, event_id


def message(row):
    """User message of the single-call judge for one row of the sheet."""
    return judge.fill(template, judge.evidence(db, *event(row)))


def decide(user):
    """(majority decision, the separate answers)."""
    answers = [judge.ask(system, user, args.model, args.prompt) for _ in range(args.times)]
    return Counter(a["decision"] for a in answers).most_common(1)[0][0], answers


if args.agent and args.row:
    answer = agent.investigate(db, *event(rows[0]), args.model)
    for n, step in enumerate(answer.pop("steps"), 1):
        result = step["result"] if args.show else "\n".join(step["result"].splitlines()[:8])
        print(f"--- step {n}: {step['tool']} {step['arguments']}\n{result}\n")
    print("--- decision ---")
    for key, value in answer.items():
        print(f"{key}: {value}")
    print(f"researchers' label: {rows[0]['agreed_label']}")
    sys.exit()

if args.row:
    user = message(rows[0])
    if args.show:
        print(f"--- system message ---\n{system}\n\n--- user message ---\n{user}\n")
    decision, answers = decide(user)
    for n, answer in enumerate(answers, 1):
        print(f"--- answer {n} of {args.times} ---")
        for key, value in answer.items():
            print(f"{key}: {value}")
    print(f"--- result ---\nmajority decision: {decision}\nresearchers' label: {rows[0]['agreed_label']}")
    sys.exit()

RESULTS.mkdir(exist_ok=True)
if args.agent:
    path, steps_path = RESULTS / f"J2 - {args.model}.csv", RESULTS / f"J2 - {args.model} steps.jsonl"
    prompt_id = hashlib.sha256((judge.PROMPT_FOLDER / agent.PROMPT).read_bytes()).hexdigest()[:12]
    fields = [*judge.FIELDS[2], "calls", "prompt_tokens", "answer_tokens", "seconds"]
    saved = list(csv.DictReader(open(path, newline="", encoding="utf-8"))) if path.exists() else []
    if saved and any(r["prompt_id"] != prompt_id for r in saved):
        sys.exit(f"{path.name} was made with another version of the prompt. Move it away first.")
    done = {r["no"] for r in saved}
    totals = Counter((r["agreed_label"], r["majority"]) for r in saved if r["call"] == "1")
    if done:
        print(f"{len(done)} warnings already done; continuing.")
    with open(path, "a", newline="", encoding="utf-8") as f, open(steps_path, "a", encoding="utf-8") as log:
        out = csv.writer(f)
        if not saved:
            out.writerow(["no", "repository", "kind", "instruction", "agreed_label", "cause", "majority",
                          "correct", "call", *fields, "model", "prompt_id"])
        for row in rows:
            if row["no"] in done:
                continue
            answers = [agent.investigate(db, *event(row), args.model) for _ in range(args.times)]
            decision = Counter(a["decision"] for a in answers).most_common(1)[0][0]
            correct = "yes" if decision == EXPECTED[row["agreed_label"]] else "no"
            totals[row["agreed_label"], decision] += 1
            for n, a in enumerate(answers, 1):
                steps = a.pop("steps")
                log.write(json.dumps({"no": row["no"], "call": n, "steps": steps}) + "\n")
                out.writerow([row["no"], row["repository"], row["kind"], row["instruction"], row["agreed_label"],
                              row["cause"], decision, correct, n, *((a | {"calls": len(steps)})[k] for k in fields),
                              judge.MODELS[args.model], prompt_id])
            log.flush()
            f.flush()
            print(f"{row['no']:>2} of {len(rows)}  {row['agreed_label']:<12} {decision:<8} "
                  f"{'right' if correct == 'yes' else 'WRONG'}  {'/'.join(a['decision'] for a in answers)}", flush=True)
    for (label, decision), n in sorted(totals.items()):
        print(f"{label}: {decision} {n}")
    print(f"Saved: {RESULTS.name}/{path.name}")
    sys.exit()

path = RESULTS / f"J1 prompt {args.prompt} - {args.model}.csv"
prompt_id = hashlib.sha256((judge.PROMPT_FOLDER / judge.PROMPTS[args.prompt]).read_bytes()).hexdigest()[:12]
totals = Counter()
with open(path, "w", newline="", encoding="utf-8") as f:
    out = csv.writer(f)
    fields = list(judge.FIELDS[args.prompt]) + ["served_by", "prompt_tokens", "answer_tokens", "seconds"]
    out.writerow(["no", "repository", "kind", "instruction", "agreed_label", "cause", "majority", "correct",
                  "call", *fields, "prompt_id"])
    for row in rows:
        decision, answers = decide(message(row))
        correct = "yes" if decision == EXPECTED[row["agreed_label"]] else "no"
        totals[row["agreed_label"], decision] += 1
        for n, a in enumerate(answers, 1):
            out.writerow([row["no"], row["repository"], row["kind"], row["instruction"], row["agreed_label"],
                          row["cause"], decision, correct, n, *(a[k] for k in fields), prompt_id])
        f.flush()
        votes = "/".join(a["decision"] for a in answers)
        print(f"{row['no']:>2} {row['agreed_label']:<12} {decision:<8} {'right' if correct == 'yes' else 'WRONG'}  {votes}",
              flush=True)
for (label, decision), n in sorted(totals.items()):
    print(f"{label}: {decision} {n}")
print(f"Saved: {RESULTS.name}/{path.name}")
