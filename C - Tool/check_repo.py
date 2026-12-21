"""Check the README of any Git repository with the README drift detector.

The repository is analysed with exactly the same components and rules as the
study (readme_drift.pipeline), in a temporary database of its own; the study
database is not read or changed. The result is a report of the README
instructions that are wrong at the latest commit, split into those broken by a
code change (with the commit that broke them) and those to check by hand, and
the drift that was fixed earlier in the history.

Usage
    python "C - Tool/check_repo.py" /path/to/a/local/clone
    python "C - Tool/check_repo.py" https://github.com/owner/name

A local clone is read, never changed (only its Git objects are read, at its
current HEAD). A GitHub URL is cloned with full history into a temporary folder
that is deleted afterwards. External links are not requested: the study checks
them in two rounds a week apart, which a single run cannot do.

Options
    --out FOLDER    where the report is saved (default: C - Tool/Reports)
    --keep-db       also save the temporary database next to the report
    --open          open the HTML report in the browser when it is ready

Each run saves the report twice, as a web page (.html) and as Markdown (.md).
"""
import argparse
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import webbrowser
from datetime import date, datetime
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from readme_drift import CLAIM_TYPES, __version__, pipeline, repository, storage  # noqa: E402

SCHEMA = HERE.parent / "B - Collection" / "database" / "schema.sql"


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True,
                          text=True, errors="replace", check=True).stdout


def repository_name(folder):
    """owner/name from a GitHub remote, otherwise local/<folder name>."""
    try:
        url = git(folder, "remote", "get-url", "origin").strip()
    except subprocess.CalledProcessError:
        url = ""
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$", url)
    return f"{m.group(1)}/{m.group(2)}" if m else f"local/{Path(folder).resolve().name}"


def temporary_database(path, folder, name):
    """Study schema (constraints on the sample relaxed) with one repository and its
    first-parent commits. Commit messages and author data are not stored."""
    schema = SCHEMA.read_text()
    schema = schema.replace("CHECK (sample_set IN ('study', 'development'))", "")
    schema = re.sub(r"CHECK \(language IN \([^)]*\)\)", "", schema)
    db = sqlite3.connect(path)
    db.executescript(schema)
    head = git(folder, "rev-parse", "HEAD").strip()
    log = git(folder, "log", "--first-parent", "--reverse", "--format=%H %cI", "HEAD").split("\n")
    commits = [line.split(" ", 1) for line in log if line]
    db.execute("INSERT INTO repository (repo_id, name, name_in_seart, sample_set, sample_order, "
               "shuffle_rank, url, licence, language, stars, commits_seart, commits_all, "
               "commits_first_parent, first_commit_date, last_commit_date, default_branch, "
               "head_commit, cloned_at, clone_folder, readme_path) "
               "VALUES (1, ?, ?, 'outside', 0, 0, ?, '', 'unknown', 0, 0, ?, ?, ?, ?, ?, ?, ?, ?, '')",
               (name, name, f"https://github.com/{name}", len(commits), len(commits),
                commits[0][1], commits[-1][1],
                git(folder, "rev-parse", "--abbrev-ref", "HEAD").strip(), head,
                datetime.now().astimezone().isoformat(timespec="seconds"), str(folder)))
    db.executemany("INSERT INTO commit_info VALUES (1, ?, ?, ?, NULL)",
                   [(sha, n, when) for n, (sha, when) in enumerate(commits, 1)])
    db.commit()
    db.close()
    return repository.Repository(1, name, "outside", "unknown", head, "", Path(folder))


def collect(db, repo, history):
    """Findings of the analysis stored in db, as plain data for the reports."""
    commits = db.execute("SELECT position, sha, committed_at FROM commit_info ORDER BY position").fetchall()
    head = len(commits)
    when = {s: d for _, s, d in commits}
    position = {s: p for p, s, _ in commits}
    head_date = commits[-1][2]
    claims = db.execute("SELECT claim_id, claim_type, text, scope, presence FROM claim").fetchall()
    last = {}                                       # claim_id -> (position, status, message, commit)
    for claim_id, commit, status, message in db.execute(
            "SELECT claim_id, commit_sha, status, evidence_message FROM check_result"):
        if status in ("valid", "invalid") and position[commit] >= last.get(claim_id, (0,))[0]:
            last[claim_id] = (position[commit], status, message, commit)
    events = {}
    for claim_id, detector, broke, fixed, how, days, ncommits, triage in db.execute(
            "SELECT claim_id, detector, breaking_commit, fixing_commit, fix_kind, days_open, "
            "commits_open, triage FROM drift_event"):
        events.setdefault(claim_id, []).append((detector, broke, fixed, how, days, ncommits, triage))

    now, present, external, not_checkable = {}, 0, 0, 0
    for claim_id, kind, text, scope, presence in claims:
        at_head = [s for s in json.loads(presence) if s[1] == head]
        if not at_head:
            continue
        present += 1
        if scope == "external":
            external += 1
            continue
        if claim_id not in last:
            not_checkable += 1
            continue
        _, status, message, checked = last[claim_id]
        if status != "invalid":
            continue
        opened = [e for e in events.get(claim_id, []) if e[2] is None and e[0] in ("D1", "D2")]
        event = next((e for e in opened if e[0] == "D1"), opened[0] if opened else None)
        proof = re.sub(r" at [0-9a-f]{7}$", "", message or "")
        item = now.setdefault((kind, text.strip()), {
            "kind": kind, "kind_name": CLAIM_TYPES[kind], "text": text.strip(), "lines": [],
            "proof": proof, "checked": checked, "event": None})
        item["lines"].append(at_head[0][2])
        if event and (item["event"] is None or (event[0] == "D1" and item["event"]["detector"] != "D1")):
            start = event[1]
            item["event"] = {"detector": event[0], "commit": start, "date": when[start][:10],
                             "days": (datetime.fromisoformat(head_date) - datetime.fromisoformat(when[start])).days,
                             "commits": head - position[start]}
    items = sorted(now.values(), key=lambda i: min(i["lines"]))
    fixed = []
    for claim_id, kind, text, *_ in claims:
        for detector, broke, fix, how, days, ncommits, triage in events.get(claim_id, []):
            if detector == "D1" and fix and triage == "kept":
                fixed.append({"kind": kind, "kind_name": CLAIM_TYPES[kind], "text": text.strip(),
                              "broke": broke, "broke_date": when[broke][:10], "fix": fix,
                              "fix_date": when[fix][:10], "how": how, "days": round(days), "commits": ncommits})
    fixed.sort(key=lambda f: f["broke_date"])
    return {"name": repo.name, "local": repo.name.startswith("local/"), "head": repo.head_commit,
            "head_date": head_date[:10], "commits": head, "today": date.today().isoformat(),
            "versions": len([e for e in history.events if e.change != "removed"]),
            "flags": {k: len(v) for k, v in history.flags.items()},
            "present": present, "external": external, "not_checkable": not_checkable,
            "broken": [i for i in items if i["event"] and i["event"]["detector"] == "D1"],
            "by_hand": [i for i in items if not (i["event"] and i["event"]["detector"] == "D1")],
            "fixed": fixed}


EXPLANATION = ("Each instruction is checked statically against the repository at every commit at which "
               "it is in the README; nothing is run and no network is used. An instruction is broken by a "
               "code change when it failed at a commit that left its README line unchanged and changed the "
               "file it depends on. Instructions that are wrong without such a commit may have been wrong "
               "when they were written, or may not be what the tool took them for; check them by hand. "
               "Warnings are suggestions for a person to review; the tool never changes the README. "
               "Repeated mentions of an instruction are listed once with all their lines. External links "
               "are not requested.")


def proof_line(item, data):
    where = "at the latest commit" if item["checked"] == data["head"] else \
        f"from commit {item['checked'][:7]}; the same at every commit since"
    return f"{item['proof']} ({where})"


def markdown(data):
    link = (lambda c: f"`{c[:7]}`") if data["local"] else \
        (lambda c: f"[{c[:7]}](https://github.com/{data['name']}/commit/{c})")
    out = [f"# README drift report: {data['name']}", "",
           f"Checked on {data['today']} with readme_drift {__version__} at commit {link(data['head'])} "
           f"({data['head_date']}; {data['commits']} first-parent commits; {data['versions']} README versions).", "",
           "## Summary", "", "| | |", "|---|---|",
           f"| Instructions in the latest README | {data['present']} |",
           f"| Broken by a code change | **{len(data['broken'])}** |",
           f"| Wrong, no commit responsible (check by hand) | {len(data['by_hand'])} |",
           f"| Not checkable | {data['not_checkable']} |",
           f"| About other projects or tools (not checked) | {data['external']} |",
           f"| Drift fixed earlier in the history | {len(data['fixed'])} |", ""]
    if data["flags"]:
        out += ["Notes on the README history: " +
                "; ".join(f"{k} ({n} commits)" for k, n in data["flags"].items()) + ".", ""]
    for title, items in (("Broken by a code change", data["broken"]),
                         ("Wrong, no commit responsible (check by hand)", data["by_hand"])):
        out += [f"## {title}", ""]
        if not items:
            out += ["None.", ""]
        for i in items:
            out.append(f"### Line {', '.join(map(str, sorted(i['lines'])))}: `{i['text'][:120]}`")
            out.append(f"- Kind: {i['kind']}. {i['kind_name']}")
            out.append(f"- Proof: {proof_line(i, data)}")
            e = i["event"]
            if e and e["detector"] == "D1":
                out.append(f"- Broken by commit {link(e['commit'])} on {e['date']}; wrong for {e['days']} days "
                           f"and {e['commits']} commits since.")
            elif e:
                out.append(f"- Wrong since commit {link(e['commit'])} ({e['date']}).")
            out.append("")
    out += ["## Drift fixed earlier in the history", ""]
    if not data["fixed"]:
        out += ["None found.", ""]
    else:
        out += ["| Instruction | Kind | Broken by | Fixed by | How | Days | Commits |",
                "|---|---|---|---|---|---|---|"]
        for f in data["fixed"]:
            out.append(f"| `{f['text'][:60]}` | {f['kind']} | {link(f['broke'])} | {link(f['fix'])} | "
                       f"{f['how']} | {f['days']} | {f['commits']} |")
        out.append("")
    out += ["## How to read this report", "", EXPLANATION, ""]
    return "\n".join(out)


STYLE = """
:root{--bg:#f6f5f2;--card:#fff;--text:#1f1e1c;--muted:#6b6a66;--line:#e4e2dc;--accent:#185fa5;
--red:#a32d2d;--red-bg:#fcebeb;--amber:#854f0b;--amber-bg:#faeeda;--green:#3b6d11;--green-bg:#eaf3de;
--tag:#3c3489;--tag-bg:#eeedfe;--chip:#f1efe8}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#1f1f1e;--text:#ecebe7;--muted:#a3a29d;
--line:#33322f;--accent:#85b7eb;--red:#f09595;--red-bg:#3a1f1f;--amber:#efb35a;--amber-bg:#3a2c16;
--green:#97c459;--green-bg:#22301a;--tag:#cecbf6;--tag-bg:#2b2850;--chip:#2a2a28}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:860px;margin:0 auto;padding:32px 16px 48px}
h1{font-size:22px;font-weight:600;margin:0 0 4px}h2{font-size:17px;font-weight:600;margin:28px 0 10px;
display:flex;align-items:center;gap:8px}.sub{color:var(--muted);font-size:13px;margin:0 0 20px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
.card{background:var(--chip);border-radius:10px;padding:12px 14px}.card .l{font-size:12px;color:var(--muted)}
.card .n{font-size:24px;font-weight:600}.card.red{background:var(--red-bg)}.card.red .l,.card.red .n{color:var(--red)}
.card.amber{background:var(--amber-bg)}.card.amber .l,.card.amber .n{color:var(--amber)}
.card.green{background:var(--green-bg)}.card.green .l,.card.green .n{color:var(--green)}
.item{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--red);border-radius:0 8px 8px 0;
padding:10px 14px;margin:0 0 10px}.item.amber{border-left-color:var(--amber)}
.top{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:baseline}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px;word-break:break-all}
.tag{font-size:12px;background:var(--tag-bg);color:var(--tag);padding:2px 8px;border-radius:6px;white-space:nowrap}
.meta{font-size:13px;color:var(--muted);margin-top:4px}.days{color:var(--red);font-weight:600}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:8px;
font-size:13px}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500}.none{color:var(--muted);font-size:14px}
.dot{width:10px;height:10px;border-radius:50%;display:inline-block}.note{font-size:13px;color:var(--muted)}
footer{margin-top:28px;font-size:13px;color:var(--muted);border-top:1px solid var(--line);padding-top:12px}
"""


def html(data):
    e = escape
    link = (lambda c: f"<code>{c[:7]}</code>") if data["local"] else \
        (lambda c: f'<a href="https://github.com/{e(data["name"])}/commit/{c}"><code>{c[:7]}</code></a>')
    def item_html(i, tone):
        ev, extra = i["event"], ""
        if ev and ev["detector"] == "D1":
            extra = (f'<div class="meta">Broken by commit {link(ev["commit"])} on {ev["date"]} · wrong for '
                     f'<span class="days">{ev["days"]} days</span>, {ev["commits"]} commits</div>')
        elif ev:
            extra = f'<div class="meta">Wrong since commit {link(ev["commit"])} ({ev["date"]})</div>'
        lines = ", ".join(map(str, sorted(i["lines"])))
        return (f'<div class="item {tone}"><div class="top"><code>{e(i["text"][:160])}</code>'
                f'<span class="tag">{e(i["kind_name"].capitalize())} · line {lines}</span></div>'
                f'<div class="meta">{e(proof_line(i, data))}</div>{extra}</div>')
    parts = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
             f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<title>README drift: {e(data['name'])}</title><style>{STYLE}</style></head><body><main>",
             f"<h1>README drift report: {e(data['name'])}</h1>",
             f"<p class='sub'>Checked {data['today']} · latest commit {link(data['head'])} ({data['head_date']}) · "
             f"{data['commits']} commits · {data['versions']} README versions · readme_drift {__version__}</p>",
             "<div class='cards'>",
             f"<div class='card'><div class='l'>Instructions</div><div class='n'>{data['present']}</div></div>",
             f"<div class='card red'><div class='l'>Broken by code</div><div class='n'>{len(data['broken'])}</div></div>",
             f"<div class='card amber'><div class='l'>Check by hand</div><div class='n'>{len(data['by_hand'])}</div></div>",
             f"<div class='card green'><div class='l'>Fixed earlier</div><div class='n'>{len(data['fixed'])}</div></div>",
             "</div>",
             f"<p class='note'>Not checkable: {data['not_checkable']} · about other projects or tools (not checked): "
             f"{data['external']}"]
    if data["flags"]:
        parts.append(" · " + e("; ".join(f"{k} ({n} commits)" for k, n in data["flags"].items())))
    parts.append("</p>")
    for title, items, tone, colour in (("Broken by a code change", data["broken"], "", "var(--red)"),
                                       ("Wrong, no commit responsible: check by hand", data["by_hand"], "amber",
                                        "var(--amber)")):
        parts.append(f"<h2><span class='dot' style='background:{colour}'></span>{title}</h2>")
        parts.append("".join(item_html(i, tone) for i in items) or "<p class='none'>None.</p>")
    parts.append("<h2><span class='dot' style='background:var(--green)'></span>Drift fixed earlier</h2>")
    if data["fixed"]:
        parts.append("<table><tr><th>Instruction</th><th>Kind</th><th>Broken by</th><th>Fixed by</th>"
                     "<th>How</th><th>Days</th></tr>")
        for f in data["fixed"]:
            parts.append(f"<tr><td><code>{e(f['text'][:80])}</code></td><td>{e(f['kind_name'])}</td>"
                         f"<td>{link(f['broke'])}<br>{f['broke_date']}</td><td>{link(f['fix'])}<br>{f['fix_date']}</td>"
                         f"<td>{e(f['how'])}</td><td>{f['days']}</td></tr>")
        parts.append("</table>")
    else:
        parts.append("<p class='none'>None found.</p>")
    parts.append(f"<footer>{e(EXPLANATION)}</footer></main></body></html>")
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser(description="Check the README of a Git repository for drift")
    ap.add_argument("source", help="path to a local Git clone, or https://github.com/owner/name")
    ap.add_argument("--out", default=str(HERE / "Reports"), help="folder for the report")
    ap.add_argument("--keep-db", action="store_true", help="also save the temporary database")
    ap.add_argument("--open", action="store_true", help="open the HTML report in the browser")
    args = ap.parse_args()

    work = Path(tempfile.mkdtemp(prefix="readme_drift_"))
    try:
        if re.match(r"https?://", args.source):
            folder = work / "clone"
            print(f"Cloning {args.source} with full history ...", flush=True)
            if subprocess.run(["git", "clone", "--quiet", args.source, str(folder)]).returncode != 0:
                sys.exit(f"Could not clone {args.source}: check that the link is correct and the "
                         f"repository is public.")
        else:
            folder = Path(args.source).expanduser().resolve()
            if not (folder / ".git").exists() and not folder.name.endswith(".git"):
                sys.exit(f"Not a Git repository: {folder}")
        name = repository_name(folder)
        database = work / "check.db"
        repo = temporary_database(database, folder, name)
        repository.DATABASE = database          # this run uses its own database only
        storage.DATABASE = database
        db = storage.connect()
        print(f"Analysing {name} ({repo.head_commit[:7]}); long histories take several minutes ...",
              flush=True)
        history, counts = pipeline.analyse(db, repo)
        data = collect(db, repo, history)
        db.close()
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        stem = f"{name.replace('/', '__')} - {date.today().isoformat()}"
        (out / f"{stem}.md").write_text(markdown(data), encoding="utf-8")
        page = out / f"{stem}.html"
        page.write_text(html(data), encoding="utf-8")
        if args.keep_db:
            shutil.copy(database, out / f"{stem}.db")
        print(f"\nInstructions in the latest README: {data['present']}")
        print(f"Broken by a code change: {len(data['broken'])}")
        print(f"Wrong, no commit responsible (check by hand): {len(data['by_hand'])}")
        print(f"Drift fixed earlier in the history: {len(data['fixed'])}")
        print(f"\nSaved: {page}\n       {out / (stem + '.md')}")
        if args.open:
            webbrowser.open(page.as_uri())
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
