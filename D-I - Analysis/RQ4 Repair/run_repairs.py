"""Steps 34-35: LLM repair of the confirmed study drift, with the locked prompts R1 and R2.

Usage:
    python run_repairs.py            generate (continues after the last saved answer), then
                                     write the blind marking sheet and its key

Events (step 34): drift events of D1 on claims labelled Drift by both researchers in the hand
check (the labelled commit), fixed by the developers in the README (line edited or removed)
with a fixing commit dated 2025 or later. The locked tool (C - Tool/readme_drift, version 1.2)
builds the prompts, asks the three models and applies the edits; nothing in it is changed.
The developers' fix is used for comparison only; it is never sent to a model.
"""
import csv
import difflib
import hashlib
import json
import random
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "C - Tool"))
from readme_drift import judge, repair, repository, storage  # noqa: E402

ITEMS = ROOT / "D-I - Analysis" / "Hand Check" / "rq3_items.csv"
PROMPTS = {"R1": True, "R2": False}
MARKS = ["mark", "failure_type", "notes"]
GUIDE = [
    ("Question", "If this edit were made just after the breaking commit, would this instruction be right?"),
    ("Correct", "The wrong instruction is fixed or properly removed, nothing useful is lost, and the formatting still works."),
    ("Incorrect", "It is still wrong, or the edit causes a new problem. Choose a failure_type as well."),
    ("Unsure", "You checked and still cannot tell. Say why in the notes."),
    ("Rule 1", "It does not have to match the developers' fix. That fix is a guide, and may have been made later, when the project had changed again."),
    ("Rule 2", "Judge only the instruction in that row. Another line that is still wrong does not count against the repair."),
    ("Rule 3", "Check names and links: open breaking_commit_url, choose Browse files, and see whether the new name or path exists there."),
    ("Still wrong", "The instruction is still incorrect after the edit."),
    ("Invented", "The edit uses a name, path, option or version that does not exist."),
    ("Removed too much", "The edit deletes something that is still right and useful."),
    ("Broken formatting", "The edit damages the Markdown, such as a table, list, link or code block."),
    ("OLD and NEW", "OLD is the text before the edit and NEW is the text after it. (removed) means the lines were deleted."),
    ("Independence", "Mark alone. Do not discuss the repairs until both copies are finished. Do not open the key file."),
]


def select(db):
    """(event_id, repository name, claim text, readme path, breaking sha, fixing sha, fix kind)."""
    labelled = [r for r in csv.DictReader(open(ITEMS)) if r["label"] == "Drift" and r["claim_id"]
                and r["group"] in ("both", "proposed only")]
    out = []
    for r in labelled:
        for row in db.execute(
                "SELECT d.event_id, p.name, c.text, c.readme_path, d.breaking_commit, d.fixing_commit, d.fix_kind, "
                "b.position, f.committed_at FROM drift_event d JOIN claim c USING(claim_id) "
                "JOIN repository p ON p.repo_id = c.repo_id "
                "JOIN commit_info b ON b.repo_id = c.repo_id AND b.sha = d.breaking_commit "
                "LEFT JOIN commit_info f ON f.repo_id = c.repo_id AND f.sha = d.fixing_commit "
                "WHERE d.claim_id = ? AND d.detector = 'D1' AND d.triage = 'kept' AND d.cause = 'code drift'",
                (int(r["claim_id"]),)):
            if str(row[7]) == r["position"] and row[6] in ("readme edited", "readme line removed") \
                    and row[8] and row[8][:4] >= "2025":
                out.append(row[:7])
    return sorted(out)


def changes(before, after, about=None):
    """(old lines, new lines) that differ; with about, only the change blocks whose old lines hold it."""
    old, new = [], []
    for block in difflib.SequenceMatcher(None, before, after, autojunk=False).get_grouped_opcodes(3):
        gone = [x for kind, a, b, _, _ in block if kind != "equal" for x in before[a:b]]
        if about is None or any(about in x for x in gone):
            old += gone
            new += [x for kind, _, _, c, d in block if kind != "equal" for x in after[c:d]]
    return old, new


def shown(old, new, about=None):
    if about and len(old) > 12:
        lines = [x for x in old if about in x]
        old = lines + [f"[and {len(old) - len(lines)} other lines, see the fixing commit]"]
    if about and len(new) > 25:
        new = new[:25] + [f"[and {len(new) - 25} more lines, see the fixing commit]"]
    return "OLD:\n" + "\n".join(old) + "\nNEW:\n" + ("\n".join(new) if any(x.strip() for x in new) else "(removed)")


def developers_fix(repo, path, fix, text):
    before, after = ((repo.read_file(c, path) or "").splitlines() for c in (f"{fix}^1", fix))
    return changes(before, after, text.strip())


def main():
    db = storage.connect()
    events = select(db)
    answers_path = HERE / "Answers.jsonl"
    prompt_id = hashlib.sha256((judge.PROMPT_FOLDER / repair.PROMPT).read_bytes()).hexdigest()[:12]
    saved = [json.loads(x) for x in open(answers_path, encoding="utf-8")] if answers_path.exists() else []
    if any(a["prompt_id"] != prompt_id for a in saved):
        sys.exit("Saved answers were made with another prompt version.")
    done = {(a["event_id"], a["prompt"], a["model"]) for a in saved}
    total = len(events) * len(PROMPTS) * 3
    print(f"{len(events)} events; {len(done)} of {total} repairs already saved.", flush=True)
    with open(answers_path, "a", encoding="utf-8") as log:
        for model in ("flash", "pro", "qwen"):
            for ev in events:
                event_id, name = ev[0], ev[1]
                repo = repository.load(name=name)[0]
                for prompt, with_change in PROMPTS.items():
                    if (event_id, prompt, model) in done:
                        continue
                    system, user, lines, bounds = repair.messages(db, repo, event_id, with_change)
                    answer = repair.ask(system, user, model)
                    fixed = repair.apply(lines, bounds, answer["edits"])
                    if answer["edits"] and (fixed is None or fixed == lines):
                        answer["action"] = "no usable answer"
                    old, new = changes(lines, fixed) if fixed else ([], [])
                    saved.append(answer | {"event_id": event_id, "prompt": prompt, "model": model, "old": old,
                                           "new": new, "prompt_id": prompt_id})
                    log.write(json.dumps(saved[-1]) + "\n")
                    log.flush()
                    print(f"{len(saved):>3} of {total}  {model:<5} event {event_id} {prompt}  {answer['action']}",
                          flush=True)

    # blind marking sheet: one row per different edit of an event; identical repairs marked once
    groups = {}
    for a in saved:
        edited = a["action"] in ("replace", "remove")
        k = (a["event_id"], "\n".join(a["old"]) + "\0" + "\n".join(a["new"]) if edited else None)
        groups.setdefault(k, []).append(a)
    info = {e[0]: e for e in events}
    marked = [k for k in groups if k[1] is not None]
    random.Random(20261219).shuffle(marked)
    codes = {k: f"P{n:03d}" for n, k in enumerate(marked, 1)}
    sheet_rows, key_rows = [], []
    for k in marked + [k for k in groups if k[1] is None]:
        event_id, name, text, path, brk, fix, kind = info[k[0]]
        repo = repository.load(name=name)[0]
        dev = developers_fix(repo, path, fix, text)
        a = groups[k][0]
        url = f"https://github.com/{name}/commit/"
        if k in codes:
            sheet_rows.append(dict(code=codes[k], repository=name, wrong_instruction=text,
                                   proposed_repair=shown(a["old"], a["new"]),
                                   developers_fix=shown(*dev, text.strip()) if dev[0] else "(no matching change found)",
                                   breaking_commit_url=url + brk, fixing_commit_url=url + fix,
                                   **{m: "" for m in MARKS}))
        for x in groups[k]:
            key_rows.append(dict(code=codes.get(k, ""), event_id=event_id, repository=name, prompt=x["prompt"],
                                 model=x["model"], action=x["action"], fix_kind=kind, summary=x["summary"],
                                 old="\n".join(x["old"]), new="\n".join(x["new"]),
                                 developers_old="\n".join(dev[0]), developers_new="\n".join(dev[1]),
                                 prompt_tokens=x["prompt_tokens"], answer_tokens=x["answer_tokens"],
                                 seconds=x["seconds"]))
    sheet_rows.sort(key=lambda r: r["code"])
    with open(HERE / "Repairs - Key (open after marking).csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(key_rows[0]))
        w.writeheader()
        w.writerows(key_rows)
    write_sheet(sheet_rows, HERE / "Repairs - Marking Sheet.xlsx")
    print(f"{len(saved)} repairs; {len(marked)} different ones to mark.")


def write_sheet(rows, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws = wb.active
    ws.title = "Marks"
    cols = list(rows[0])
    ws.append(cols)
    for r in rows:
        ws.append([r[c] for c in cols])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    widths = dict(code=7, repository=24, wrong_instruction=30, proposed_repair=50, developers_fix=50,
                  breaking_commit_url=18, fixing_commit_url=18, mark=12, failure_type=22, notes=40)
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = widths.get(c, 15)
    for col, values in (("mark", ["Correct", "Incorrect", "Unsure"]),
                        ("failure_type", ["Still wrong", "Invented", "Removed too much", "Broken formatting"])):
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
    g = wb.create_sheet("How to mark")      # the rules used on the development set, unchanged
    g.column_dimensions["A"].width = 18
    g.column_dimensions["B"].width = 110
    for row in GUIDE:
        g.append(list(row))
        for cell in g[g.max_row]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(path)


if __name__ == "__main__":
    main()
