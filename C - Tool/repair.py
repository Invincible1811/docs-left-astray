"""LLM repair of the confirmed development warnings, with R1 (sees the code change) and R2.

    python repair.py --row 23 --model flash    both prompts on one warning, compared with the
                                               developers' fix; --show prints the messages
    python repair.py --all                     every true drift, both prompts, the three models;
                                               saves the answers and the marking sheet in
                                               Repair Results - Development/. If it stops, the
                                               same command continues after the last repair.
The developers' fix is used for comparison only; it is never sent to the model. The marking
sheet gives no model or prompt: the codes are explained in the key, opened after marking.
Identical repairs of one warning are marked once. Repairs without an edit are not marked.
"""
import argparse
import csv
import difflib
import hashlib
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from readme_drift import judge, repair, repository, storage  # noqa: E402

LABELS = HERE / "Labels - Development" / "Review - Development Warnings - Final.csv"
RESULTS = HERE / "Repair Results - Development"
PROMPTS = {"R1": True, "R2": False}
MARKS = ["mark_researcher_1", "mark_researcher_2", "agreed_mark", "failure_type", "notes"]

parser = argparse.ArgumentParser(description="LLM repair, R1 and R2")
group = parser.add_mutually_exclusive_group(required=True)
group.add_argument("--row", type=int, help="row number in the final labelling sheet")
group.add_argument("--all", action="store_true", help="every true drift, with the three models")
parser.add_argument("--model", choices=judge.MODELS, default="flash", help="model used with --row")
parser.add_argument("--show", action="store_true", help="print the messages sent to the model")
args = parser.parse_args()

with open(LABELS, newline="", encoding="utf-8") as f:
    rows = [r for r in csv.DictReader(f) if r["agreed_label"] == "True drift" and (args.all or int(r["no"]) == args.row)]
if not rows:
    sys.exit(f"Row {args.row} is a false alarm; there is nothing to repair.")
db = storage.connect()


def event(row):
    """(repository, event number), found by repository, kind, text and breaking commit."""
    repo = repository.load(name=row["repository"])[0]
    return repo, db.execute(
        "SELECT MIN(event_id) FROM drift_event JOIN claim USING (claim_id) WHERE detector = 'D1' AND repo_id = ? "
        "AND claim_type = ? AND TRIM(text) = ? AND breaking_commit = ?",
        (repo.repo_id, int(row["kind"][0]), row["instruction"].strip(),
         row["breaking_commit_url"].rsplit("/", 1)[1])).fetchone()[0]


def changes(before, after, about=None):
    """(old lines, new lines) that differ. With about, only the blocks of changes (as in a
    diff, at most six unchanged lines apart) whose old lines hold that text."""
    old, new = [], []
    for block in difflib.SequenceMatcher(None, before, after, autojunk=False).get_grouped_opcodes(3):
        gone = [x for kind, a, b, _, _ in block if kind != "equal" for x in before[a:b]]
        if about is None or any(about in x for x in gone):
            old += gone
            new += [x for kind, _, _, c, d in block if kind != "equal" for x in after[c:d]]
    return old, new


def shown(old, new, about=None):
    """The change as text for a spreadsheet cell (no cell starts with a formula sign). In a
    long change, only the old lines that hold the text about are written out."""
    if about and len(old) > 12:
        lines = [x for x in old if about in x]
        old = lines + [f"[and {len(old) - len(lines)} other lines, see the fixing commit]"]
    if about and len(new) > 25:
        new = new[:25] + [f"[and {len(new) - 25} more lines, see the fixing commit]"]
    return "OLD:\n" + "\n".join(old) + "\nNEW:\n" + ("\n".join(new) if any(x.strip() for x in new) else "(removed)")


def developers_fix(repo, row):
    """(old lines, new lines) of the developers' change to the instruction."""
    if not row["fixing_commit_url"]:
        return [], []
    fix = row["fixing_commit_url"].rsplit("/", 1)[1]
    before, after = ((repo.read_file(c, row["readme"]) or "").splitlines() for c in (f"{fix}^1", fix))
    return changes(before, after, row["instruction"].strip())


def automatic(row, old, new, fix):
    """Comparison of a repair with the developers' fix, by rule."""
    words = lambda lines: set(re.findall(r"[\w./#@:-]{3,}", "\n".join(lines)))  # noqa: E731
    text, kept = row["instruction"].strip(), [x.strip() for x in new if x.strip()]
    if not fix[0]:
        return "no fix to compare"
    if kept and all(x in [y.strip() for y in fix[1]] for x in kept):
        return "same lines"
    added = words(new) - words(old)
    if added and added <= words(fix[1]):
        return "same new value"
    if row["how_it_ended"] == "readme line removed" and text not in "\n".join(new):
        return "instruction gone in both"
    return "different"


if args.row:
    row, (repo, event_id) = rows[0], event(rows[0])
    for name, with_change in PROMPTS.items():
        system, user, lines, bounds = repair.messages(db, repo, event_id, with_change)
        if args.show:
            print(f"===== {name}: message =====\n{system}\n\n{user}\n")
        answer = repair.ask(system, user, args.model)
        fixed = repair.apply(lines, bounds, answer["edits"])
        print(f"===== {name} =====\naction: {answer['action']}\nsummary: {answer['summary']}")
        print("the edits cannot be applied" if fixed is None else
              shown(*changes(lines, fixed)) if fixed != lines else "(no change)")
        print(f"tokens: {answer['prompt_tokens']} + {answer['answer_tokens']}, {answer['seconds']} s\n")
    print("===== developers' fix =====\n" + shown(*developers_fix(repo, row), row["instruction"].strip()))
    sys.exit()

# ---------- every true drift ----------
RESULTS.mkdir(exist_ok=True)
answers_path, sheet_path, key_path = (RESULTS / n for n in (
    "Answers.jsonl", "Repairs - Marking Sheet.csv", "Repairs - Key (open after marking).csv"))
prompt_id = hashlib.sha256((judge.PROMPT_FOLDER / repair.PROMPT).read_bytes()).hexdigest()[:12]
saved = [json.loads(line) for line in open(answers_path, encoding="utf-8")] if answers_path.exists() else []
if any(a["prompt_id"] != prompt_id for a in saved):
    sys.exit("The saved answers were made with another version of the prompt. Move them away first.")
done = {(a["no"], a["prompt"], a["model"]) for a in saved}
total = len(rows) * len(PROMPTS) * len(judge.MODELS)
if done:
    print(f"{len(done)} of {total} repairs already done; continuing.")
with open(answers_path, "a", encoding="utf-8") as log:
    for model in ("flash", "pro", "qwen"):
        for row in rows:
            for name, with_change in PROMPTS.items():
                if (row["no"], name, model) in done:
                    continue
                repo, event_id = event(row)
                system, user, lines, bounds = repair.messages(db, repo, event_id, with_change)
                answer = repair.ask(system, user, model)
                fixed = repair.apply(lines, bounds, answer["edits"])
                if answer["edits"] and (fixed is None or fixed == lines):
                    answer["action"] = "no usable answer"
                old, new = changes(lines, fixed) if fixed else ([], [])
                saved.append(answer | {"no": row["no"], "prompt": name, "model": model, "old": old, "new": new,
                                       "prompt_id": prompt_id})
                log.write(json.dumps(saved[-1]) + "\n")
                log.flush()
                print(f"{len(saved):>2} of {total}  {model:<5} row {row['no']:>2} {name}  {answer['action']}", flush=True)

if sheet_path.exists():
    with open(sheet_path, newline="", encoding="utf-8-sig") as f:
        if any(r[m].strip() for r in csv.DictReader(f) for m in MARKS):
            sys.exit("The marking sheet already has marks; it was not changed.")
groups = {}                                          # one entry per different repair of a warning
for a in saved:
    edited = a["action"] in ("replace", "remove")
    groups.setdefault((a["no"], "\n".join(a["old"]) + "\0" + "\n".join(a["new"]) if edited else None), []).append(a)
by_no = {r["no"]: r for r in rows}
marked = [k for k in groups if k[1] is not None]
random.Random(42).shuffle(marked)
marked.sort(key=lambda k: int(k[0]))
codes = {k: f"P{n:02d}" for n, k in enumerate(marked, 1)}
with open(sheet_path, "w", newline="", encoding="utf-8-sig") as f, open(key_path, "w", newline="", encoding="utf-8") as g:
    sheet, key = csv.writer(f), csv.writer(g)
    sheet.writerow(["code", "row", "repository", "wrong_instruction", "what_the_check_found", "proposed_repair",
                    "developers_fix", "breaking_commit_url", "fixing_commit_url", *MARKS])
    key.writerow(["code", "row", "prompt", "model", "action", "compared_with_developers_fix", "summary",
                  "prompt_tokens", "answer_tokens", "seconds"])
    for k in marked + [k for k in groups if k[1] is None]:
        row = by_no[k[0]]
        fix = developers_fix(repository.load(name=row["repository"])[0], row)
        a = groups[k][0]
        if k in codes:
            sheet.writerow([codes[k], row["no"], row["repository"], row["instruction"], row["evidence_at_break"],
                            shown(a["old"], a["new"]), shown(*fix, row["instruction"].strip()) if fix[0] else "(not fixed)",
                            row["breaking_commit_url"], row["fixing_commit_url"], *[""] * len(MARKS)])
        for a in groups[k]:
            key.writerow([codes.get(k, ""), row["no"], a["prompt"], a["model"], a["action"],
                          automatic(row, a["old"], a["new"], fix) if k in codes else "", a["summary"],
                          a["prompt_tokens"], a["answer_tokens"], a["seconds"]])
print(f"{len(saved)} repairs; {len(marked)} different ones to mark.\nSaved: {RESULTS.name}/{sheet_path.name}")
