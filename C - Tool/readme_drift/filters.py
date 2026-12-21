"""Triage of drift events: rules that every warning must pass before it is reported.

Rejected events are kept in the database with the reason (drift_event.triage),
never deleted, so that the effect of each rule can be measured (ablation).

Rules (applied in this order; the first that applies gives the reason)
    T1 duplicate      an event of the same repository, detector, kind, instruction
                      text and breaking commit already exists (the same README
                      problem mentioned several times); the event of the first
                      mention is kept
    F1 built-in name  a code name (kind 3) that belongs to the language platform or
                      to package metadata rather than to the project: JavaScript and
                      Node.js globals and core objects, Python built-ins and
                      standard-library modules, package.json fields
    F2 generated file a path or link (kinds 4 and 7) that the project's own source code
                      still names as a quoted string at the breaking commit (outside
                      comments, tests, examples and build output): the file is created
                      in the user's project by the tool, so removing the repository's
                      own copy does not break the instruction
    F3 historical     the README line says the path or name belongs to the past
                      ("was called", "formerly", "previously", "renamed from",
                      "moved from", "used to be", "old name")
Kept events have triage = "kept".

Observed cases on the development repositories (1 December 2026)
    T1  agent-harness-kit: .codex/config.toml mentioned six times, CLAUDE.md six times,
        all with the same breaking commit
    F1  lmstudio-js AbortController and process.stdout.write; drive-desktop
        devDependencies

Rules added after the labelling of the development warnings (14 December 2026)
    F2  agent-harness-kit: 15 of the 18 false alarms (.claude/mcp.json, CLAUDE.md,
        AGENTS.md, opencode.json, ...), all still written by src/ after the commit
        that deleted the repository's own copy
    F3  eplan-mcp: "the server folder was called eplan-p8-mcp-server/ before 0.2.0"
"""
import json
import re

from . import checks

JS_GLOBALS = {
    "AbortController", "AbortSignal", "Array", "ArrayBuffer", "Blob", "Boolean", "Buffer",
    "BigInt", "console", "crypto", "Date", "document", "Error", "EventTarget", "fetch",
    "FormData", "Function", "globalThis", "Headers", "Intl", "JSON", "localStorage", "Map",
    "Math", "module", "Number", "Object", "performance", "process", "Promise", "Proxy",
    "queueMicrotask", "ReadableStream", "Reflect", "RegExp", "Request", "require", "Response",
    "sessionStorage", "Set", "setImmediate", "setInterval", "setTimeout", "String",
    "structuredClone", "Symbol", "TextDecoder", "TextEncoder", "URL", "URLSearchParams",
    "WeakMap", "WeakSet", "WebSocket", "window", "Worker", "WritableStream", "exports",
    "fs", "path", "os", "http", "https", "child_process", "util", "events", "stream",
}
PYTHON_BUILTINS = {
    "print", "len", "open", "dict", "list", "str", "int", "float", "bool", "tuple", "set",
    "range", "enumerate", "zip", "map", "filter", "sorted", "isinstance", "super", "type",
    "Exception", "ValueError", "KeyError", "TypeError", "RuntimeError", "None", "True", "False",
    "os", "sys", "json", "re", "pathlib", "Path", "subprocess", "logging", "asyncio",
    "datetime", "typing", "collections", "functools", "itertools", "argparse", "__init__",
    "__main__", "__name__", "__file__",
}
PACKAGE_FIELDS = {"dependencies", "devDependencies", "peerDependencies", "optionalDependencies",
                  "scripts", "engines", "main", "module", "exports", "bin", "files", "workspaces",
                  "install_requires", "extras_require", "entry_points", "console_scripts"}


def builtin_name(text):
    """True if a code name belongs to the platform or package metadata."""
    name = re.sub(r"\(.*\)$", "", text.strip())
    root = name.split(".")[0]
    return root in JS_GLOBALS or root in PYTHON_BUILTINS or name in PACKAGE_FIELDS


NOT_SOURCE = re.compile(r"(^|/)(tests?|__tests__|spec|specs|fixtures?|examples?|dist|build|out|"
                        r"vendor)/|\.(test|spec)\.[a-z]+$")
PAST = re.compile(r"\b(was|were) (called|named)\b|\bformerly\b|\bpreviously\b|\brenamed from\b|"
                  r"\bmoved from\b|\bused to be\b|\bold name\b", re.IGNORECASE)


def generated_by(repo, commit, text):
    """Source file that still names the path as a quoted string at commit, or None."""
    path = re.sub(r"^\./", "", text.strip().strip("'\"`")).rstrip("/")
    if not path or path.startswith("#"):
        return None
    literal = re.compile(r"([\"'`])(\./)?" + re.escape(path) + r"/?\1")
    found = checks._git(repo, "grep", "-l", "-I", "-F", "-e", path, commit, "--",
                        *checks.CODE_GLOBS, *checks.NOT_EVIDENCE)
    for line in found.splitlines():
        source = line.split(":", 1)[1]
        if not NOT_SOURCE.search(source) and literal.search(checks._without_comments(repo, commit, source)):
            return source
    return None


def historical(line):
    """True if a README line presents the path or name as a past one."""
    return bool(PAST.search(line or ""))


def triage(events):
    """events: dicts with event_id, detector, repo_id, claim_type, text, breaking_commit,
    and optionally generated_by (source file or None) and readme_line (text).
    Returns {event_id: "kept" or reason}."""
    decision, first = {}, {}
    for e in sorted(events, key=lambda e: e["event_id"]):
        key = (e["repo_id"], e["detector"], e["claim_type"], e["text"].strip(), e["breaking_commit"])
        if key in first:
            decision[e["event_id"]] = f"T1 duplicate of event {first[key]}"
            continue
        first[key] = e["event_id"]
        if e["claim_type"] == 3 and builtin_name(e["text"]):
            decision[e["event_id"]] = "F1 built-in name"
            continue
        if e["claim_type"] in (4, 7) and e.get("generated_by"):
            decision[e["event_id"]] = f"F2 generated file (named in {e['generated_by']})"
            continue
        if historical(e.get("readme_line")):
            decision[e["event_id"]] = "F3 historical mention"
            continue
        decision[e["event_id"]] = "kept"
    return decision


def readme_line(repo, commit, at, presence):
    """Text of the README line holding the instruction at the breaking commit."""
    for start, end, line, path in presence:
        if at is not None and start <= at <= end and line:
            lines = (repo.read_file(commit, path) or "").splitlines()
            return lines[line - 1] if line <= len(lines) else None
    return None


def apply(db, repo):
    """Run the triage on the stored drift events of one repository."""
    rows = db.execute("SELECT d.event_id, d.detector, c.repo_id, c.claim_type, c.text, d.breaking_commit, "
                      "c.presence FROM drift_event d JOIN claim c USING (claim_id) WHERE c.repo_id = ?",
                      (repo.repo_id,)).fetchall()
    position = dict(db.execute("SELECT sha, position FROM commit_info WHERE repo_id = ?", (repo.repo_id,)))
    keys = ("event_id", "detector", "repo_id", "claim_type", "text", "breaking_commit")
    events = []
    for row in rows:
        e = dict(zip(keys, row))
        commit = e["breaking_commit"]
        if e["claim_type"] in (4, 7):
            e["generated_by"] = generated_by(repo, commit, e["text"])
        e["readme_line"] = readme_line(repo, commit, position.get(commit), json.loads(row[6]))
        events.append(e)
    decision = triage(events)
    db.executemany("UPDATE drift_event SET triage = ? WHERE event_id = ?",
                   [(reason, event_id) for event_id, reason in decision.items()])
    db.commit()
    return decision
