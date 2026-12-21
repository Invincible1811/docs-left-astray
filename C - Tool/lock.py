"""Lock the tool, or check that nothing has changed since it was locked.

    python lock.py            check every locked file against the lock record
    python lock.py --create   create the lock (once; an existing lock is never replaced)
    python lock.py --repair "reason"
                              lock a new version after the repair of a fault that stopped the
                              program. The prompts must be unchanged and the version number new;
                              the record of the earlier version is kept (Lock Record - version)
        --affects "a/b c/d"   the only study repositories whose results the repair can change;
                              the results of the earlier version stay valid for the others

Locked: the detector's rules, the judges, the repair, all prompts, and detect.py. The lock
is a list of SHA-256 fingerprints (Lock Record.json), a readable record (Lock Record.md) and
a copy of the locked files (Locked Tool - version.zip).
"""
import argparse
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from readme_drift import __version__ as VERSION, agent, judge  # noqa: E402

RECORD, READABLE = HERE / "Lock Record.json", HERE / "Lock Record.md"
COPY = HERE / f"Locked Tool - {VERSION}.zip"
PACKAGES = ["bashlex", "markdown-it-py", "tree-sitter", "tree-sitter-javascript", "tree-sitter-python",
            "tree-sitter-typescript"]


def fingerprints():
    """{file: SHA-256} of the files that decide the results."""
    files = [HERE / "detect.py", *(HERE / "readme_drift").glob("*.py"), *(HERE / "prompts").glob("*.md")]
    return {f.relative_to(HERE).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(files)}


def combined(files):
    """One fingerprint for all files together."""
    return hashlib.sha256("\n".join(f"{h}  {name}" for name, h in sorted(files.items())).encode()).hexdigest()


def qwen_digest():
    """Fingerprint of the local model, from Ollama."""
    with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=10) as reply:
        return next(m["digest"] for m in json.load(reply)["models"] if m["name"] == judge.MODELS["qwen"])


parser = argparse.ArgumentParser(description="Lock the tool or check the lock")
parser.add_argument("--create", action="store_true", help="create the lock")
parser.add_argument("--repair", metavar="REASON", help="lock a repaired version and record the reason")
parser.add_argument("--affects", metavar="NAMES", default="", help="the only study repositories affected by the repair")
args = parser.parse_args()
now = fingerprints()

if not (args.create or args.repair):
    if not RECORD.exists():
        sys.exit("The tool is not locked.")
    lock = json.loads(RECORD.read_text())
    changed = sorted(f for f in now.keys() | lock["files"].keys() if now.get(f) != lock["files"].get(f))
    if combined(lock["files"]) != lock["fingerprint"]:
        sys.exit("The lock record itself was changed.")
    if changed:
        sys.exit("CHANGED since the lock:\n" + "\n".join(f"  {f}" for f in changed))
    print(f"Unchanged since the lock of {lock['locked_at'][:10]} (version {lock['version']}, {len(now)} files).")
    sys.exit()

old = json.loads(RECORD.read_text()) if RECORD.exists() else None
if args.create and old:
    sys.exit("The tool is already locked; the lock was not changed.")
changed = []
if args.repair:
    if not old or VERSION == old["version"] or COPY.exists():
        sys.exit("A repair needs an existing lock and a new version number.")
    changed = sorted(f for f in now.keys() | old["files"].keys() if now.get(f) != old["files"].get(f))
    if any(f.startswith("prompts/") for f in changed):
        sys.exit("A prompt was changed; the repair was not locked.")
tests = subprocess.run([sys.executable, str(HERE / "test_detector.py")], capture_output=True, text=True)
if tests.returncode:
    sys.exit("The tests fail; the tool was not locked.\n" + tests.stdout + tests.stderr)
lock = {"version": VERSION, "locked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "fingerprint": combined(now), "tests": tests.stdout.strip().splitlines()[-1],
        "models": old["models"] if old else {judge.MODELS["qwen"]: f"local, digest {qwen_digest()}",
                   judge.MODELS["flash"]: "DeepSeek API", judge.MODELS["pro"]: "DeepSeek API"},
        "settings": {"local model": judge.OPTIONS, "DeepSeek reasoning effort": judge.EFFORT,
                     "J2 tool calls at most": agent.MAX_CALLS},
        "software": {"Python": platform.python_version(),
                     "Git": subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.split()[2],
                     **{p: importlib.metadata.version(p) for p in PACKAGES}},
        "files": now}
lock["repairs"] = old.get("repairs", []) if old else []
if old:
    lock["repairs"].append({"version": VERSION, "date": lock["locked_at"][:10], "reason": args.repair,
                            "files changed": changed, "replaces": old["fingerprint"],
                            "affects": args.affects.split()})
    for path in (RECORD, READABLE):
        path.rename(path.with_stem(f"{path.stem} - {old['version']}"))
RECORD.write_text(json.dumps(lock, indent=2) + "\n")
with zipfile.ZipFile(COPY, "w", zipfile.ZIP_DEFLATED) as z:
    for name in [*now, "lock.py", "test_detector.py", RECORD.name]:
        z.write(HERE / name, name)
repairs = "".join(f"- **Version {r['version']}, {r['date']}.** {r['reason']} Files changed: "
                  f"{', '.join(r['files changed'])}. The record and copy of the earlier version are kept."
                  + (f" Only {' and '.join(r['affects'])} can be affected and were run again; the results of the "
                     "earlier version are used for the other repositories." if r.get("affects") else "") + "\n"
                  for r in lock["repairs"]) or "None.\n"
row = lambda d: "\n".join(f"| {k} | {v} |" for k, v in d.items())  # noqa: E731
READABLE.write_text(f"""# Lock record

The rules, judges, repair and prompts below are not changed after this date. Check with `python lock.py`.

| | |
|---|---|
| Version | {VERSION} |
| Locked | {lock['locked_at']} |
| Tests | {lock['tests']} |
| Fingerprint of all files (SHA-256) | `{lock['fingerprint']}` |

## Use on the study repositories
- Detection (RQ1, RQ2): rules only, no LLM.
- Judge J1: prompt version 2, three models, three runs per warning, majority decision. Version 1 is kept for the record and not used.
- Judge J2: DeepSeek V4.1 Flash and DeepSeek V4 Pro, three runs per warning, majority decision.
- Repair R1 and R2: three models, one answer per model and prompt.

A fault that stops the program may be repaired only if the repair leaves the rules and prompts as they are; it is then recorded here with its date, reason and a new version number.

## Repairs
{repairs}
## Models
The weights of the local model are identified by their digest. The DeepSeek models are hosted: the provider can change them, so the date of every run is reported.

| Model | Identification |
|---|---|
{row(lock['models'])}

## Software
| Name | Version |
|---|---|
{row(lock['software'])}

## Files
| File | SHA-256 |
|---|---|
{row(now)}
""")
print(f"Locked: version {VERSION}, {len(now)} files.\nFingerprint: {lock['fingerprint']}")
