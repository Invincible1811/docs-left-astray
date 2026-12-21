"""ASTRAY end to end: detect README drift, judge each warning, suggest a fix, and let a
person approve it.

Steps
    1. Detect   the locked detector (readme_drift 1.2) replays the history of the repository
                and finds instructions broken by a code change, with the breaking commit.
    2. Triage   the locked triage rules keep one warning per problem and drop generated files.
                Only drift that is still open at the latest commit is passed on.
    3. Judge    the locked agent judge J2 with DeepSeek V4 Pro checks each warning three
                times; the warning is kept unless the majority rejects it.
    4. Suggest  the locked repair prompt R1, shown the breaking change, proposes an edit of
                the README for each confirmed warning (DeepSeek V4 Pro).
    5. Approve  each suggestion is shown to the person running the tool, who accepts, edits
                or rejects it. Nothing is changed without that approval.

The study components are used exactly as locked; this script only runs them in order and
reports the result. The model never changes the README by itself.

Usage
    python "C - Tool/astray.py" https://github.com/owner/name
    python "C - Tool/astray.py" /path/to/a/local/clone

Options
    --runs N          judge runs per warning, majority decides (default 3, as in the study)
    --max N           at most N warnings are judged, most recent first (default 10)
    --workers N       model calls run at the same time (default 16)
    --no-review       do not ask; save the suggestions as pending in the report
    --apply           for a local clone, write accepted fixes into its README.md
    --out FOLDER      where the report is saved (default: C - Tool/Reports)
    --open            open the HTML report when it is ready

The DeepSeek key is read from the macOS Keychain (deepseek-api-key) or DEEPSEEK_API_KEY.
Each run saves a report (.md and .html) and, if any fix was accepted, the corrected README
and a patch that can be applied with git apply.
"""
import argparse
import dataclasses
import json
import threading
import difflib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_repo  # noqa: E402
from readme_drift import CLAIM_TYPES, __version__, agent, pipeline, repair, repository, storage  # noqa: E402

JUDGE_MODEL = "pro"
REPAIR_MODEL = "pro"
WORKERS = 16                     # model calls run at the same time

BOLD, DIM, RED, GREEN, AMBER, END = "\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[33m", "\033[0m"
if not sys.stdout.isatty():
    BOLD = DIM = RED = GREEN = AMBER = END = ""


def say(text=""):
    print(text, flush=True)


# 1-2 Detect and triage ----------------------------------------------------------------------

def open_warnings(db, limit):
    """Kept D1 drift still open at the latest commit, most recent first."""
    rows = db.execute(
        "SELECT d.event_id, c.claim_type, c.text, d.breaking_commit, ci.committed_at, d.days_open, d.commits_open "
        "FROM drift_event d JOIN claim c USING (claim_id) "
        "JOIN commit_info ci ON ci.sha = d.breaking_commit "
        "WHERE d.detector = 'D1' AND d.triage = 'kept' AND d.cause = 'code drift' AND d.fixing_commit IS NULL "
        "ORDER BY ci.position DESC").fetchall()
    warnings = [{"event_id": e, "kind": k, "kind_name": CLAIM_TYPES[k], "text": t.strip(), "commit": s,
                 "date": when[:10], "days": round(days), "commits": n} for e, k, t, s, when, days, n in rows]
    return warnings[:limit], len(warnings)


# Each worker thread reads Git through its own connection: the persistent git cat-file
# process of a Repository cannot be shared between threads.
_local = threading.local()


def own(repo):
    if getattr(_local, "repo", None) is None or _local.repo.folder != repo.folder:
        _local.repo = dataclasses.replace(repo, sample_set=f"outside-{threading.get_ident()}")
    return _local.repo


# 3 Judge -----------------------------------------------------------------------------------

def judge_once(repo, event_id):
    repo = own(repo)
    db = storage.connect()                           # one connection per thread
    try:
        return agent.investigate(db, repo, event_id, model=JUDGE_MODEL)
    except Exception as error:                       # a failed call counts as no decision
        return {"decision": "none", "readme_meaning": "", "change_effect": f"(judge failed: {error})",
                "readme_status": "", "steps": [], "prompt_tokens": 0, "answer_tokens": 0, "seconds": 0}
    finally:
        db.close()


def majority(answers):
    votes = Counter(a["decision"] for a in answers)
    return "reject" if votes["reject"] > len(answers) / 2 else "confirm"


# 4 Suggest ---------------------------------------------------------------------------------

def readme_of(db, event_id):
    """Path of the README that holds the instruction at the breaking commit."""
    commit, presence = db.execute("SELECT breaking_commit, presence FROM drift_event JOIN claim USING (claim_id) "
                                  "WHERE event_id = ?", (event_id,)).fetchone()
    at = db.execute("SELECT position FROM commit_info WHERE sha = ?", (commit,)).fetchone()[0]
    return next(path for start, end, line, path in json.loads(presence) if start <= at <= end)


def suggest(repo, warning):
    """Repair proposed with R1, mapped from the breaking commit onto the latest README."""
    repo = own(repo)
    db = storage.connect()
    try:
        path = readme_of(db, warning["event_id"])
        head_readme = repo.read_file(repo.head_commit, path) or ""
        system, user, lines, bounds = repair.messages(db, repo, warning["event_id"], with_change=True)
        answer = repair.ask(system, user, model=REPAIR_MODEL)
    except Exception as error:
        return {"action": "no usable answer", "summary": f"(repair failed: {error})", "old": [], "new": [],
                "applies": False, "path": "", "prompt_tokens": 0, "answer_tokens": 0}
    finally:
        db.close()
    out = {k: answer[k] for k in ("action", "summary", "prompt_tokens", "answer_tokens")}
    out.update(old=[], new=[], applies=False, path=path)
    if answer["action"] not in ("replace", "remove"):
        return out
    edited = repair.apply(lines, bounds, answer["edits"])
    if edited is None:
        out["action"] = "no usable answer"
        return out
    first = min(e[0] for e in answer["edits"])
    last = max(e[1] for e in answer["edits"])
    tail = len(lines) - last                          # lines after the edited block, unchanged
    out["old"] = lines[first - 1:last]
    out["new"] = edited[first - 1:len(edited) - tail]
    # the README may have changed since the breaking commit: apply only where the old block is unique
    head = head_readme.splitlines()
    starts = [i for i in range(len(head) - len(out["old"]) + 1) if head[i:i + len(out["old"])] == out["old"]]
    if len(starts) == 1:
        out["applies"], out["head_line"] = True, starts[0] + 1
    return out


# 5 Approve ---------------------------------------------------------------------------------

def count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def times(n):
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def plain_action(s, path="README.md"):
    """One plain sentence that says exactly what to change in the README."""
    line = s.get("head_line")
    n = len(s["old"])
    where = (f"line {line}" if n == 1 else f"lines {line} to {line + n - 1}") if line else "the lines shown below"
    if not s["new"]:
        return f"Delete {where} of {path}."
    return f"In {path}, replace {where} with the new text below."


def show_diff(old, new, start):
    for line in old:
        say(f"  {RED}- {line}{END}")
    for line in new:
        say(f"  {GREEN}+ {line}{END}")
    if not new:
        say(f"  {DIM}(the line is removed){END}")


def review(item, name, number=1, total=1):
    w, j, s = item["warning"], item["judge"], item["suggestion"]
    say(f"\n{BOLD}{w['kind_name'].capitalize()}: {w['text'][:100]}{END}")
    say(f"  Broken by commit {w['commit'][:7]} on {w['date']}; wrong for {w['days']} days, {w['commits']} commits.")
    say(f"  Verification: confirmed in {j['confirm']} of {j['runs']} assessments. {j['change_effect'][:300]}")
    if s["action"] not in ("replace", "remove"):
        say(f"  {AMBER}No fix suggested ({s['action']}). {s['summary'][:200]}{END}")
        return "no suggestion", None
    say(f"  {BOLD}What to do:{END} {plain_action(s)}")
    say(f"  Why: {s['summary'][:300]}")
    show_diff(s["old"], s["new"], s.get("head_line"))
    if not s["applies"]:
        say(f"  {AMBER}The README has changed since that commit; apply this fix by hand.{END}")
    say(f"\n  {BOLD}>>> Your decision needed (fix {number} of {total}).{END} Accepting records the fix in the report "
        f"and the patch file;\n      it does not change the project on GitHub.")
    while True:
        choice = input(f"  {BOLD}[a]ccept, [e]dit, [r]eject, [s]kip?{END} ").strip().lower()[:1]
        if choice == "a":
            return "accepted", s["new"]
        if choice == "r":
            return "rejected", None
        if choice == "s":
            return "skipped", None
        if choice == "e":
            say("  Type the new text; an empty line ends it (nothing at all removes the line).")
            new = []
            while (line := input("  > ")) != "":
                new.append(line)
            return "edited", new


def corrected_readme(text, items):
    """README with the accepted fixes; a fix that overlaps one already applied is left for the
    person to apply by hand (it is marked as not applying)."""
    lines, taken = text.splitlines(), []
    for item in sorted((i for i in items if i["final"] is not None and i["suggestion"]["applies"]),
                       key=lambda i: -i["suggestion"]["head_line"]):
        first = item["suggestion"]["head_line"]
        last = first + max(len(item["suggestion"]["old"]), 1) - 1
        if any(first <= b and a <= last for a, b in taken):
            item["suggestion"]["applies"] = False
            continue
        lines[first - 1:first - 1 + len(item["suggestion"]["old"])] = item["final"]
        taken.append((first, last))
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


# Report ------------------------------------------------------------------------------------

TOOL_TEXT = {"read_file": "read", "search_code": "searched the code for", "show_commit": "examined the changes in",
             "list_folder": "listed the folder"}
DECISION_TEXT = {"accepted": "Accepted by the reviewer", "edited": "Accepted with changes by the reviewer",
                 "rejected": "Declined by the reviewer", "skipped": "Deferred by the reviewer",
                 "pending": "Awaiting review", "no suggestion": "No correction available",
                 "withdrawn by the judge": "Not applicable (warning withdrawn)"}


REVIEW_SUMMARY = {"accepted": "accepted", "edited": "accepted with changes", "rejected": "declined",
                  "skipped": "deferred", "pending": "awaiting review", "no suggestion": "without a proposed correction",
                  "withdrawn by the judge": "withdrawn before review"}


def evidence_trail(steps):
    """Plain description of the evidence the judge consulted."""
    out = []
    for step in steps:
        a = step["arguments"]
        when = {"before": " before the commit", "after": " at the commit"}.get(a.get("when"), "")
        target = a.get("text") or a.get("path") or "the commit as a whole"
        if step["tool"] == "show_commit" and not a.get("path"):
            out.append("examined the commit message and the list of changed files")
        else:
            out.append(f"{TOOL_TEXT.get(step['tool'], step['tool'])} `{target}`{when}")
    return out


def report_markdown(run):
    link = (lambda c: f"`{c[:7]}`") if run["local"] else \
        (lambda c: f"[{c[:7]}](https://github.com/{run['name']}/commit/{c})")
    items = run["items"]
    out = [f"# README Drift Assessment: {run['name']}", "",
           f"Prepared on {run['today']} with ASTRAY (readme_drift {__version__}). The assessment covers the root "
           f"README of the repository at commit {link(run['head'])}, the latest of {run['commits']} first-parent "
           f"commits.", "",
           "## 1. Summary", "",
           "| Stage | Outcome |", "|---|---|",
           f"| Detection | {run['open_total']} README instructions were found to have been invalidated by a code "
           f"change and were still present at the latest commit{run['judged_note']}. |",
           f"| Verification | {count(run['confirmed'], 'warning was', 'warnings were')} confirmed as drift; "
           f"{count(run['rejected'], 'was', 'were')} withdrawn as false alarms. |",
           f"| Correction | {count(run['suggested'], 'correction was', 'corrections were')} proposed for the confirmed "
           f"warnings. |",
           f"| Review | {run['decisions']}. |",
           f"| Resources | {run['minutes']} minutes; {run['tokens_in']:,} input and {run['tokens_out']:,} output "
           f"tokens. |", "",
           "## 2. Method", "",
           "**Detection.** Each README instruction (installation and build commands, command-line usage, code "
           "names, file paths, version requirements, environment variables and internal links) is linked to the "
           "file in the repository that makes it true, its evidence file. The history of the repository is "
           "replayed commit by commit, and each instruction is checked statically against the code; no code is "
           "executed. A warning is raised when an instruction that was valid before a commit fails after it, the "
           "README line itself is unchanged, and the commit modified the evidence file. That commit is reported "
           "as the breaking commit. Rule-based triage removes repeated warnings and files generated by the "
           "project.", "",
           f"**Verification.** Each warning is assessed by a language-model agent (DeepSeek V4 Pro). The agent "
           f"receives the README text around the instruction, the result of the static check before and after "
           f"the breaking commit, and the change to the evidence file. It may then gather further evidence with "
           f"four read-only operations (reading a file, searching the code, examining the changes in the commit, "
           f"and listing a folder), limited to 12 operations and restricted to two snapshots of the repository: "
           f"the breaking commit and the commit immediately before it. It has no access to later commits, the "
           f"internet or any human labels. The agent states what the instruction tells the reader and what the "
           f"commit changed, and then either confirms the warning as drift or withdraws it as a false alarm. Each "
           f"warning is assessed {times(items[0]['judge']['runs'] if items else 3)} independently; it is withdrawn "
           f"only if a majority of the assessments withdraw it.", "",
           "**Correction.** For each confirmed warning, the language model is shown the README section, the "
           "failing instruction and the change made by the breaking commit, and proposes an edit to the README. "
           "The proposal is located in the current README; if the surrounding text has changed since the breaking "
           "commit, it must be applied manually.", "",
           "**Review.** No correction is applied automatically. Each proposal is presented to a reviewer, who "
           "accepts, amends, declines or defers it. Accepted corrections are saved as a patch.", "",
           "## 3. Findings", ""]
    for n, i in enumerate(items, 1):
        w, j, s = i["warning"], i["judge"], i["suggestion"]
        verdict = ("Confirmed as drift" if j["decision"] == "confirm" else "Withdrawn as a false alarm")
        out += [f"### 3.{n} {w['kind_name'].capitalize()}: `{w['text'][:120]}`", "",
                f"- **Breaking commit:** {link(w['commit'])}, {w['date']}. The instruction has been incorrect for "
                f"{w['days']} days and {w['commits']} commits.",
                f"- **Verification:** {verdict} ({j['confirm']} of {j['runs']} assessments confirmed it).",
                f"- **Reading of the instruction:** {j['readme_meaning']}",
                f"- **Effect of the commit:** {j['change_effect']}"]
        trail = evidence_trail(j.get("steps", []))
        if trail:
            out.append(f"- **Evidence consulted:** the agent " + "; ".join(trail) + ".")
        if s:
            if s["old"]:
                final = i["final"] if i["decision"] == "edited" and i["final"] is not None else s["new"]
                shown = dict(s, new=final)
                out.append(f"- **What to do:** {plain_action(shown)}"
                           + (" The reviewer edited the model's proposal." if i["decision"] == "edited" else ""))
                out.append(f"- **Why:** {s['summary']}")
                out += ["", "Current text:", "", "```"] + s["old"] + ["```", ""]
                out += (["Replace with:", "", "```"] + final + ["```", ""]) if final else ["Replace with: nothing (the line is deleted).", ""]
            else:
                out.append(f"- **Proposed correction:** none. {s['summary']}")
            by_hand = i["decision"] in ("accepted", "edited") and not s["applies"]
            out.append(f"- **Review:** {DECISION_TEXT.get(i['decision'], i['decision'])}"
                       + (" (to be applied manually, because the README has changed since the breaking commit "
                          "or another correction covers the same lines)." if by_hand else "."))
        else:
            out.append(f"- **Review:** {DECISION_TEXT[i['decision']]}.")
        out.append("")
    out += ["## 4. Terms", "",
            "- **Drift:** a README instruction that became incorrect because of a change to the code, while the "
            "README itself was not updated.",
            "- **Confirmed:** the verification agent judged that the instruction is incorrect because of the "
            "breaking commit.",
            "- **Withdrawn:** the verification agent judged that the instruction is still correct, or that it "
            "does not refer to the project itself; no correction is proposed.",
            "- **Breaking commit:** the commit after which the instruction first failed its check.", ""]
    return "\n".join(out)


def report_html(run):
    e = escape
    md = report_markdown(run)
    body, in_code = [], False
    for line in md.split("\n"):
        if line.startswith("```"):
            body.append("<pre>" if not in_code else "</pre>")
            in_code = not in_code
            continue
        if in_code:
            colour = "del" if line.startswith("- ") else "ins"
            body.append(f"<span class='{colour}'>{e(line)}</span>")
            continue
        text = e(line)
        text = re.sub(r"\[(`?)([0-9a-f]{7})\1\]\((https://[^)]+)\)", r"<a href='\3'><code>\2</code></a>", text)
        text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
        text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
        if line.startswith("# "):
            body.append(f"<h1>{text[2:]}</h1>")
        elif line.startswith("### "):
            body.append(f"<h3>{text[4:]}</h3>")
        elif line.startswith("## "):
            body.append(f"<h2>{text[3:]}</h2>")
        elif line.startswith("| Stage"):
            body.append("<table>")
        elif line.startswith("|---"):
            continue
        elif line.startswith("| "):
            cells = [c.strip() for c in text.strip("|").split("|")]
            body.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
            if line.startswith("| Resources"):
                body.append("</table>")
        elif line.startswith("- "):
            body.append(f"<p class='li'>{text[2:]}</p>")
        elif line:
            body.append(f"<p>{text}</p>")
    style = ("body{font:15px/1.55 -apple-system,Segoe UI,Arial,sans-serif;max-width:880px;margin:32px auto;"
             "padding:0 16px;color:#1f2933}h1{font-size:22px}h2{font-size:18px;margin-top:30px}h3{font-size:15px;margin-top:22px}p{text-align:justify}"
             "table{border-collapse:collapse;width:100%}td{border:1px solid #cbd2d9;padding:6px 10px}"
             "pre{background:#f2f4f7;padding:10px;border-radius:6px;white-space:pre-wrap}"
             ".del{color:#b42318;display:block}.ins{color:#0f766e;display:block}.li{margin:4px 0 4px 12px}"
             "code{font-family:Menlo,monospace;font-size:13px}a{color:#0f766e}")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>ASTRAY: {e(run['name'])}</title>"
            f"<style>{style}</style></head><body>{''.join(body)}</body></html>")


# Main --------------------------------------------------------------------------------------

def main():
    global WORKERS
    ap = argparse.ArgumentParser(description="Detect, judge and repair README drift, with human approval")
    ap.add_argument("source", help="path to a local Git clone, or https://github.com/owner/name")
    ap.add_argument("--runs", type=int, default=3, help="judge runs per warning (default 3)")
    ap.add_argument("--max", type=int, default=10, help="most warnings to judge (default 10)")
    ap.add_argument("--workers", type=int, default=WORKERS, help="model calls at the same time (default 16)")
    ap.add_argument("--no-review", action="store_true", help="do not ask; leave suggestions pending")
    ap.add_argument("--apply", action="store_true", help="write accepted fixes into a local clone")
    ap.add_argument("--out", default=str(HERE / "Reports"), help="folder for the report")
    ap.add_argument("--open", action="store_true", help="open the HTML report")
    args = ap.parse_args()

    started = time.monotonic()
    WORKERS = max(1, args.workers)
    work = Path(tempfile.mkdtemp(prefix="astray_"))
    try:
        remote = bool(re.match(r"https?://", args.source))
        if remote:
            folder = work / "clone"
            say(f"Cloning {args.source} ...")
            if subprocess.run(["git", "clone", "--quiet", args.source, str(folder)]).returncode != 0:
                sys.exit(f"Could not clone {args.source}.")
        else:
            folder = Path(args.source).expanduser().resolve()
            if not (folder / ".git").exists():
                sys.exit(f"Not a Git repository: {folder}")
        name = check_repo.repository_name(folder)
        database = work / "astray.db"
        repo = check_repo.temporary_database(database, folder, name)
        repository.DATABASE = storage.DATABASE = database
        db = storage.connect()

        say(f"\n{BOLD}1-2  Detect and triage{END}  {name} at {repo.head_commit[:7]}")
        pipeline.analyse(db, repo)
        commits = db.execute("SELECT count(*) FROM commit_info").fetchone()[0]
        warnings, total = open_warnings(db, args.max)
        db.close()
        say(f"     {commits} commits replayed; {total} instructions broken by a code change and still open"
            + (f"; judging the {len(warnings)} most recent" if total > len(warnings) else ""))
        for w in warnings:
            say(f"     {DIM}{w['kind_name']}: {w['text'][:70]}  (commit {w['commit'][:7]}, {w['days']} days){END}")

        items = []
        if warnings:
            say(f"\n{BOLD}3    Judge{END}  J2 agent, DeepSeek V4 Pro, {args.runs} runs per warning ...")
            with ThreadPoolExecutor(WORKERS) as pool:
                futures = {(w["event_id"], r): pool.submit(judge_once, repo, w["event_id"])
                           for w in warnings for r in range(args.runs)}
                for w in warnings:
                    answers = [futures[(w["event_id"], r)].result() for r in range(args.runs)]
                    decision = majority(answers)
                    pick = next(a for a in answers if a["decision"] == decision) if any(
                        a["decision"] == decision for a in answers) else answers[0]
                    votes = Counter(a["decision"] for a in answers)
                    judged = {"decision": decision, "votes": ", ".join(f"{n} {d}" for d, n in votes.items()),
                              "readme_meaning": pick.get("readme_meaning", ""),
                              "change_effect": pick.get("change_effect", ""),
                              "steps": pick.get("steps", []), "runs": len(answers),
                              "confirm": votes["confirm"], "reject": votes["reject"],
                              "tokens": (sum(a["prompt_tokens"] for a in answers),
                                         sum(a["answer_tokens"] for a in answers))}
                    mark = f"{GREEN}confirmed{END}" if decision == "confirm" else f"{AMBER}withdrawn{END}"
                    say(f"     {mark}  {w['text'][:60]}  ({judged['votes']})")
                    items.append({"warning": w, "judge": judged, "suggestion": None, "decision": "withdrawn by the judge",
                                  "final": None})

            confirmed = [i for i in items if i["judge"]["decision"] == "confirm"]
            if confirmed:
                say(f"\n{BOLD}4    Suggest{END}  repair prompt R1 with the breaking change, DeepSeek V4 Pro ...")
                with ThreadPoolExecutor(WORKERS) as pool:
                    for item, s in zip(confirmed, pool.map(lambda i: suggest(repo, i["warning"]),
                                                           confirmed)):
                        item["suggestion"] = s
                        item["decision"] = "pending"
                        say(f"     {s['action']}: {item['warning']['text'][:60]}")

                say(f"\n{BOLD}5    Approve{END}  each fix is shown for a person to decide")
                reviewable = [i for i in confirmed if i["suggestion"]["action"] in ("replace", "remove")]
                for item in confirmed:
                    if args.no_review or item not in reviewable:
                        if item["suggestion"]["action"] not in ("replace", "remove"):
                            item["decision"] = "no suggestion"
                            if not args.no_review:
                                review(item, name)
                        continue
                    item["decision"], item["final"] = review(item, name, reviewable.index(item) + 1, len(reviewable))

        accepted = [i for i in items if i["final"] is not None]
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        stem = f"ASTRAY {name.replace('/', '__')} - {datetime.now().strftime('%Y-%m-%d %H.%M')}"
        patch = ""
        for readme_path in sorted({i["suggestion"]["path"] for i in accepted}):
            group = [i for i in accepted if i["suggestion"]["path"] == readme_path]
            head_readme = repo.read_file(repo.head_commit, readme_path) or ""
            fixed = corrected_readme(head_readme, group)
            patch += "".join(difflib.unified_diff(head_readme.splitlines(True), fixed.splitlines(True),
                                                  f"a/{readme_path}", f"b/{readme_path}"))
            if args.apply and not remote:
                (folder / readme_path).write_text(fixed, encoding="utf-8")
                say(f"\nWritten into {folder / readme_path} (not committed).")
        if patch:
            (out / f"{stem}.patch").write_text(patch, encoding="utf-8")
        decisions = Counter(i["decision"] for i in items)
        tokens_in = sum(i["judge"]["tokens"][0] + ((i["suggestion"] or {}).get("prompt_tokens") or 0) for i in items)
        tokens_out = sum(i["judge"]["tokens"][1] + ((i["suggestion"] or {}).get("answer_tokens") or 0) for i in items)
        judged_note = f", {len(items)} judged (most recent)" if total > len(items) else ""
        run = {"judged_note": judged_note, "name": name, "local": name.startswith("local/"), "head": repo.head_commit, "commits": commits,
               "today": date.today().isoformat(), "open_total": total, "items": items,
               "confirmed": sum(i["judge"]["decision"] == "confirm" for i in items),
               "rejected": sum(i["judge"]["decision"] == "reject" for i in items),
               "suggested": sum(bool(i["suggestion"]) and i["suggestion"]["action"] in ("replace", "remove")
                                for i in items),
               "decisions": "; ".join(f"{n} {REVIEW_SUMMARY[d]}" for d, n in decisions.items())
                            or "No warnings required review",
               "minutes": round((time.monotonic() - started) / 60, 1), "tokens_in": tokens_in, "tokens_out": tokens_out}
        (out / f"{stem}.md").write_text(report_markdown(run), encoding="utf-8")
        page = out / f"{stem}.html"
        page.write_text(report_html(run), encoding="utf-8")
        say(f"\n{BOLD}Done{END} in {run['minutes']} minutes: {run['confirmed']} confirmed as drift, "
            f"{run['rejected']} withdrawn as false alarms; review: {run['decisions']}.")
        say(f"Report: {page}")
        if patch:
            say(f"Fix:    {out / (stem + '.patch')}")
        if args.open:
            webbrowser.open(page.as_uri())
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
