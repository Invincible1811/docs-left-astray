"""Tests of the detector on a synthetic repository with known answers.

The test builds a small Git repository in a temporary folder:
    c1  README with seven kinds of instruction; code, manifest and docs that make
        all of them true
    c2  the option --out is replaced by --output (README unchanged)
    m   a branch that moves docs/setup.md to docs/install.md and edits the README
        is merged (README change through a merge commit)
    c4  the class Parser is renamed to Reader
    c5  README.md is renamed to readme.md (same content)
    c6  the option --out is restored
    c7  the import example is removed from the README
It then checks the README history, the parser, the classification, the checks
and the evidence files against the expected answers.

Usage
    python "C - Tool/test_detector.py"
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from readme_drift import checks, claims, evidence, links, parser, readme_history  # noqa: E402
from readme_drift.repository import Repository  # noqa: E402

FAILURES = []
COUNT = [0]


def expect(label, actual, expected):
    COUNT[0] += 1
    if actual != expected:
        FAILURES.append(f"{label}: expected {expected!r}, got {actual!r}")


README = """# MyTool
Requires Python 3.9 or later.

## Installation
```bash
pip install mytool
```

## Usage
```console
$ mytool convert --out results.csv
done
```
Set the `MYTOOL_API_KEY` environment variable.
Edit `config/settings.yaml` and see the [guide](docs/setup.md#getting-started).

```python
from mytool import Parser
```
"""
CLI = """import argparse
import os

# legacy_helper was removed; see --verbose in the docs
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("{option}", help="see also --format")
    key = os.environ.get("MYTOOL_API_KEY")
"""
FILES = {
    "README.md": README,
    "pyproject.toml": '[project]\nname = "mytool"\nrequires-python = ">=3.9"\n\n'
                      '[project.scripts]\nmytool = "mytool.cli:main"\n',
    "src/mytool/__init__.py": "from .parser import Parser\n",
    "src/mytool/parser.py": "class Parser:\n    pass\n",
    "src/mytool/cli.py": CLI.format(option="--out"),
    "config/settings.yaml": "debug: false\ntoken_name: OTHER_KEY\n",
    ".env.example": "LISTED_KEY=\n",
    ".nvmrc": "20\n",
    "src/mytool/meta.py": 'META_KEY = "acme/facts"\n',
    "docs/setup.md": "# Setup\n\n## Getting started\n",
}


class TestRepository(Repository):
    def first_parent_commits(self):
        out = self.git("log", "--first-parent", "--reverse", "--format=%H %cI", "HEAD")
        return [tuple(line.split(" ", 1)) for line in out.splitlines()]


def git(folder, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@test.invalid",
           "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@test.invalid"}
    return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True,
                          check=True, env=env).stdout.strip()


def write(folder, path, text):
    target = Path(folder) / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def build_repository(folder):
    git(folder, "init", "-q", "-b", "main")
    for path, text in FILES.items():
        write(folder, path, text)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "c1")
    write(folder, "src/mytool/cli.py", CLI.format(option="--output"))
    git(folder, "commit", "-q", "-am", "c2")
    git(folder, "checkout", "-q", "-b", "feature")
    git(folder, "mv", "docs/setup.md", "docs/install.md")
    write(folder, "README.md", README.replace("# MyTool", "# MyTool\n\nA small tool."))
    git(folder, "commit", "-q", "-am", "feature")
    git(folder, "checkout", "-q", "main")
    git(folder, "merge", "-q", "--no-ff", "-m", "m", "feature")
    write(folder, "src/mytool/parser.py", "class Reader:\n    pass\n")
    write(folder, "src/mytool/__init__.py", "from .parser import Reader\n")
    git(folder, "commit", "-q", "-am", "c4")
    git(folder, "mv", "README.md", "readme.md")
    git(folder, "commit", "-q", "-m", "c5")
    write(folder, "src/mytool/cli.py", CLI.format(option="--out"))
    git(folder, "commit", "-q", "-am", "c6")
    text = (Path(folder) / "readme.md").read_text()
    write(folder, "readme.md", text.replace("```python\nfrom mytool import Parser\n```\n", ""))
    git(folder, "commit", "-q", "-am", "c7")
    return git(folder, "log", "--first-parent", "--reverse", "--format=%H").split()


def main():
    with tempfile.TemporaryDirectory() as folder:
        c1, c2, m, c4, c5, c6, c7 = build_repository(folder)
        repo = TestRepository(1, "test/mytool", "development", "Python", c7, "readme.md", Path(folder))

        # README history (step 1)
        history = readme_history.build(repo)
        changes = [(e.commit, e.change, e.via_merge) for e in history.events]
        expect("README history", changes,
               [(c1, "added", False), (m, "modified", True), (c5, "renamed", False),
                (c7, "modified", False)])

        # Parser (step 2)
        pieces = parser.parse(README)
        commands = [p.text for p in pieces if p.kind == "command"]
        expect("commands", commands, ["pip install mytool", "mytool convert --out results.csv"])
        inline = [p.text for p in pieces if p.kind == "inline code"]
        expect("inline code", inline, ["MYTOOL_API_KEY", "config/settings.yaml"])
        link = [p for p in pieces if p.kind == "link"][0]
        expect("link", (link.target, link.line_start), ("docs/setup.md#getting-started", 15))
        linked = parser.parse("See [`acme/data`](https://example.org/acme/data) and [`docs/x.md`](docs/x.md).\n")
        expect("inline code in an external link's text is not a piece",
               [p.text for p in linked if p.kind == "inline code"], ["docs/x.md"])
        moved = parser.parse("\n\n\n" + README)
        expect("fingerprint stable when lines move",
               [p.fingerprint for p in moved], [p.fingerprint for p in pieces])
        retarget = parser.parse(README.replace("docs/setup.md", "docs/install.md"))
        expect("fingerprint changes when a link target changes",
               [p.fingerprint for p in retarget if p.kind == "link"] == [link.fingerprint], False)

        # Classification (step 3)
        project = claims.project_facts(repo, c1)
        expect("project package and command", ("mytool" in project.packages, "mytool" in project.commands),
               (True, True))
        kinds = {p.text if p.kind != "link" else p.target:
                 claims.classify({**p.__dict__, "repo_name": repo.name}, project) for p in pieces}
        expect("kind of pip install", kinds["pip install mytool"], (1, "internal"))
        expect("kind of CLI command", kinds["mytool convert --out results.csv"], (2, "internal"))
        expect("kind of variable", kinds["MYTOOL_API_KEY"], (6, "internal"))
        expect("kind of path", kinds["config/settings.yaml"], (4, "internal"))
        expect("kind of link", kinds["docs/setup.md#getting-started"], (7, "internal"))
        block = [p for p in pieces if p.kind == "code block" and p.language == "python"][0]
        expect("import claim", [c[0] for c in claims.import_claims(
            {**block.__dict__, "repo_name": repo.name}, project)], ["from mytool import Parser"])
        expect("prose version", [c[0] for c in claims.prose_versions(README, project)],
               ["Requires Python 3.9 or later"])
        expect("placeholder", claims.classify({"kind": "inline code", "text": "path/to/file.py",
                                               "sentence": "", "repo_name": repo.name}, project), None)

        # Checks (step 4) and evidence (step 5)
        def claim(kind, text, piece_kind="", path="README.md"):
            return {"claim_type": kind, "text": text, "scope": "internal", "piece_kind": piece_kind,
                    "readme_path": path, "first_seen_commit": c1, "last_seen_commit": c5}

        cases = [
            ("pip install at c1", claim(1, "pip install mytool"), c1, "valid"),
            ("option at c1", claim(2, "mytool convert --out results.csv"), c1, "valid"),
            ("option removed at c2", claim(2, "mytool convert --out results.csv"), c2, "invalid"),
            ("unknown command", claim(2, "othertool run"), c1, "invalid"),
            ("import at c1", claim(3, "from mytool import Parser", "import"), c1, "valid"),
            ("class renamed at c4", claim(3, "from mytool import Parser", "import"), c4, "invalid"),
            ("name only in a comment", claim(3, "legacy_helper"), c1, "invalid"),
            ("function defined", claim(3, "main()"), c1, "valid"),
            ("module of that name", claim(3, "mytool.cli"), c1, "valid"),
            ("name used but not defined (library)", claim(3, "argparse.ArgumentParser"), c1, "not checkable"),
            ("class defined, then renamed", claim(3, "Parser"), c4, "invalid"),
            ("path at c1", claim(4, "config/settings.yaml"), c1, "valid"),
            ("path with wrong case", claim(4, "Config/settings.yaml"), c1, "invalid"),
            ("owner/name used as a string in the code", claim(4, "acme/facts"), c1, "not checkable"),
            ("the repository's own name", claim(4, "test/mytool"), c1, "not checkable"),
            ("owner/name form, nowhere", claim(4, "acme/other"), c1, "invalid"),
            ("missing folder with a slash", claim(4, "acme/facts/"), c1, "invalid"),
            ("version", claim(5, "Requires Python 3.9 or later"), c1, "valid"),
            ("wrong version", claim(5, "Requires Python 3.8 or later"), c1, "invalid"),
            ("option only in a comment", claim(2, "mytool convert --verbose"), c1, "invalid"),
            ("option only in a help text", claim(2, "mytool convert --format"), c1, "not checkable"),
            ("option nowhere in the code", claim(2, "mytool convert --colour"), c1, "invalid"),
            ("help option of the parser", claim(2, "mytool --help"), c1, "valid"),
            ("Node version pinned in .nvmrc", claim(5, "Requires Node 18 or newer"), c1, "valid"),
            ("Node version above the pin", claim(5, "Requires Node 22 or newer"), c1, "invalid"),
            ("variable", claim(6, "MYTOOL_API_KEY"), c1, "valid"),
            ("variable named but not read", claim(6, "OTHER_KEY"), c1, "not checkable"),
            ("variable nowhere", claim(6, "MISSING_KEY"), c1, "invalid"),
            ("variable listed in .env.example", claim(6, "LISTED_KEY"), c1, "valid"),
            ("system variable", claim(6, "JAVA_HOME"), c1, "not checkable"),
            ("link and heading at c1", claim(7, "docs/setup.md#getting-started"), c1, "valid"),
            ("missing heading", claim(7, "docs/setup.md#installing"), c1, "invalid"),
            ("link after the file moved", claim(7, "docs/setup.md#getting-started"), m, "invalid"),
            ("anchor in the README", claim(7, "#usage"), c1, "valid"),
        ]
        for label, c, commit, status in cases:
            expect(f"check: {label}", checks.check_instruction(repo, commit, c)[0], status)

        expected_evidence = [
            (claim(2, "mytool convert --out results.csv"), "src/mytool/cli.py"),
            (claim(4, "config/settings.yaml"), "config/settings.yaml"),
            (claim(5, "Requires Python 3.9 or later"), "pyproject.toml"),
            (claim(6, "MYTOOL_API_KEY"), "src/mytool/cli.py"),
            (claim(7, "docs/setup.md#getting-started"), "docs/setup.md"),
        ]
        for c, path in expected_evidence:
            expect(f"evidence of '{c['text']}'", evidence.find_evidence(repo, c), path)

        # Re-checking over time (step 6)
        from readme_drift import replay
        changes = replay.changed_files(repo)
        expect("files changed by the merge (vs first parent)", sorted(changes[m]),
               ["README.md", "docs/install.md", "docs/setup.md"])
        commits = [c1, c2, m, c4, c5]
        spans = [[1, 2, 10, "README.md"], [3, 4, 12, "README.md"], [5, 5, 12, "readme.md"]]

        def timeline(c):
            c = dict(c, presence=spans, evidence_file=evidence.find_evidence(repo, c))
            return [(commits.index(r[0]) + 1, r[1], r[4]) for r in replay.replay_claim(repo, c, commits, changes)]
        expect("timeline of the option", timeline(claim(2, "mytool convert --out results.csv")),
               [(1, "valid", "both"), (2, "invalid", "evidence"), (3, "invalid", "readme"),
                (5, "invalid", "readme")])
        expect("timeline of the link", timeline(claim(7, "docs/setup.md#getting-started")),
               [(1, "valid", "both"), (3, "invalid", "both"), (5, "invalid", "readme")])
        expect("pickaxe commits of Reader", [commits.index(x) + 1 for x in commits
                                              if x in replay.pickaxe(repo, "Reader")], [4])
        no_evidence = dict(claim(3, "Reader"), presence=spans, evidence_file=None)
        expect("timeline of a name added in another file (pickaxe)",
               [(commits.index(r[0]) + 1, r[1], r[4]) for r in replay.replay_claim(repo, no_evidence, commits, changes)],
               [(1, "invalid", "readme"), (3, "invalid", "readme"), (4, "valid", "code"), (5, "valid", "readme")])
        expect("timeline of the import", timeline(claim(3, "from mytool import Parser", "import")),
               [(1, "valid", "both"), (3, "valid", "readme"), (4, "invalid", "evidence"),
                (5, "invalid", "readme")])

        # Drift events (step 7)
        from readme_drift import drift
        all_commits = [c1, c2, m, c4, c5, c6, c7]
        full = [[1, 2, 10, "README.md"], [3, 4, 12, "README.md"], [5, 6, 12, "readme.md"], [7, 7, 12, "readme.md"]]

        def events(c, presence):
            c = dict(c, presence=presence, evidence_file=evidence.find_evidence(repo, c))
            checks_ = [(all_commits.index(r[0]) + 1, r[1], r[4])
                       for r in replay.replay_claim(repo, c, all_commits, changes)]
            return sorted(drift.events_for_claim(c, checks_, 7, set()))
        expect("drift of the option (fixed by restoring it)",
               events(claim(2, "mytool convert --out results.csv"), full),
               [("D1", 2, 6, "claim valid again"), ("D2", 2, 6, "claim valid again")])
        expect("drift of the link (still open)", events(claim(7, "docs/setup.md#getting-started"), full),
               [("D1", 3, None, None), ("D2", 3, None, None)])
        expect("drift of the import (README line removed)",
               events(claim(3, "from mytool import Parser", "import"), full[:3]),
               [("D1", 4, 7, "readme line removed"), ("D2", 4, 7, "readme line removed"),
                ("D3", 4, 7, "readme line removed")])
        rule = {"claim_type": 2, "presence": [[1, 5, 1, "README.md"]]}
        expect("change at a README-only commit: D2 only",
               drift.events_for_claim(rule, [(1, "valid", "readme"), (3, "invalid", "readme")], 5, set()),
               [("D2", 3, None, None)])
        expect("break found only by the pickaxe: no D1 attribution, a D2 warning",
               drift.events_for_claim(rule, [(1, "valid", "readme"), (3, "invalid", "code")], 5, set()),
               [("D2", 3, None, None)])
        expect("wrong from the start: no D1 drift, a D2 warning",
               drift.events_for_claim(rule, [(1, "invalid", "both"), (3, "invalid", "evidence")], 5, set()),
               [("D2", 1, None, None)])
        gap = {"claim_type": 2, "presence": [[1, 2, 1, "README.md"], [4, 5, 1, "README.md"]]}
        expect("restored after a gap while invalid: no D1 drift, a D2 warning",
               drift.events_for_claim(gap, [(1, "valid", "both"), (4, "invalid", "readme")], 5, set()),
               [("D2", 4, None, None)])
        expect("README line edited",
               drift.events_for_claim({"claim_type": 2, "presence": [[1, 3, 1, "README.md"]]},
                                      [(1, "valid", "both"), (2, "invalid", "evidence")], 5, {4}),
               [("D1", 2, 4, "readme edited"), ("D2", 2, 4, "readme edited")])

        # Triage (step 9)
        from readme_drift import filters
        sample = [
            {"event_id": 1, "detector": "D1", "repo_id": 1, "claim_type": 4, "text": "CLAUDE.md", "breaking_commit": "b1"},
            {"event_id": 2, "detector": "D1", "repo_id": 1, "claim_type": 4, "text": "CLAUDE.md", "breaking_commit": "b1"},
            {"event_id": 3, "detector": "D1", "repo_id": 1, "claim_type": 4, "text": "CLAUDE.md", "breaking_commit": "b2"},
            {"event_id": 4, "detector": "D1", "repo_id": 1, "claim_type": 3, "text": "AbortController", "breaking_commit": "b3"},
            {"event_id": 5, "detector": "D1", "repo_id": 1, "claim_type": 3, "text": "process.stdout.write", "breaking_commit": "b3"},
            {"event_id": 6, "detector": "D1", "repo_id": 1, "claim_type": 3, "text": "createMollieClient()", "breaking_commit": "b3"},
            {"event_id": 7, "detector": "D2", "repo_id": 1, "claim_type": 4, "text": "CLAUDE.md", "breaking_commit": "b1"},
            {"event_id": 8, "detector": "D1", "repo_id": 1, "claim_type": 4, "text": ".mcp.json", "breaking_commit": "b4",
             "generated_by": "src/core/materializer/claude-code.ts"},
            {"event_id": 9, "detector": "D1", "repo_id": 1, "claim_type": 4, "text": "server/", "breaking_commit": "b5",
             "readme_line": "> **Moved:** the server folder was called `server/` before version 0.2.0."},
            {"event_id": 10, "detector": "D1", "repo_id": 1, "claim_type": 4, "text": "scripts/gate.sh", "breaking_commit": "b6",
             "generated_by": None, "readme_line": "| 2 | Gate | see `scripts/gate.sh` |"},
        ]
        expect("triage", filters.triage(sample),
               {1: "kept", 2: "T1 duplicate of event 1", 3: "kept", 4: "F1 built-in name",
                5: "F1 built-in name", 6: "kept", 7: "kept",
                8: "F2 generated file (named in src/core/materializer/claude-code.ts)",
                9: "F3 historical mention", 10: "kept"})
        expect("historical wording", [filters.historical(x) for x in (
            "formerly known as `cli/`", "Previously this lived in `lib/`", "renamed from `old.py`",
            "Run `scripts/build.sh` to build", "Moved to a new home", None)],
            [True, True, True, False, False, False])
        expect("generated-file rule ignores tests and build output",
               [bool(filters.NOT_SOURCE.search(x)) for x in (
                   "test/hooks/a.test.js", "src/__tests__/x.ts", "dist/cli/htmlhint.js", "src/cli.ts",
                   "src/commands/init.ts", "src/x.spec.ts")],
               [True, True, True, False, False, True])

        # LLM judge: prompts and answers
        from readme_drift import judge
        for version in judge.PROMPTS:
            fields = {"repository", "section", "instruction", "kind_name", "message_before", "message_after",
                      "commit_subject", "evidence_file", "evidence_diff", "readme_excerpt"}
            filled = judge.fill(judge.prompt_parts(version)[1], {k: "{decision}" if k == "section" else k for k in fields})
            expect(f"prompt {version} uses every field", [k for k in fields if "{" + k + "}" in filled], [])
        good = {"readme_meaning": "a", "readme_status": "past", "change_effect": "b", "decision": "reject"}
        expect("judge answers", [judge.parse(x, 2) for x in (
            json.dumps(good), json.dumps(good | {"decision": "maybe"}), "  ", '{"decision": "reject"}')],
            [good, None, None, None])

        # LLM judge agent: the loop ends with a decision and respects the limit of calls
        from types import SimpleNamespace
        from readme_drift import agent
        original = agent.messages, agent.Tools
        agent.messages = lambda *_: ("system", "user", "c")
        agent.Tools = lambda *_: SimpleNamespace(call=lambda name, arguments: "result")
        offered = []

        def endless(model, conversation, tools):
            """A model that searches as long as it is offered a search tool."""
            names = [t["function"]["name"] for t in tools]
            offered.append(names)
            name, arguments = ("search_code", {}) if "search_code" in names else ("submit_decision", good)
            return {"role": "assistant", "tool_calls": [{"id": "1", "function": {
                "name": name, "arguments": json.dumps(arguments)}}]}, 1, 1

        outcome = agent.investigate(None, None, 1, chat=endless)
        agent.messages, agent.Tools = original
        expect("agent limit of calls", (len(outcome["steps"]), offered[-1], outcome["decision"]),
               (agent.MAX_CALLS, ["submit_decision"], "reject"))

        # LLM repair: section shown to the model, and edits applied by rule
        from readme_drift import repair
        page = ["# A", "x", "## B", "```bash", "# not a heading", "run old", "```", "## C", "y"]
        expect("README section", (repair.section_bounds(page, 6), repair.section_bounds(page, 2)), ((3, 7), (1, 2)))
        expect("edits", [repair.apply(page, (3, 7), e) for e in (
            [(6, 6, "run new")], [(5, 5, ""), (6, 6, "a\nb")], [(2, 2, "z")], [(5, 6, "p"), (6, 6, "q")])],
            [page[:5] + ["run new"] + page[6:], page[:4] + ["a", "b"] + page[6:], None, None])
        expect("repair answers", [repair.parse(json.dumps(x)) is not None for x in (
            {"summary": "s", "action": "replace", "edits": [{"first_line": 6, "last_line": 6, "new_text": "n"}]},
            {"summary": "s", "action": "not enough information", "edits": []},
            {"summary": "s", "action": "replace", "edits": []}, {"summary": "s"})], [True, True, False, False])

        # Repairs of version 1.1: a submodule in the root or in .github, and a README not in UTF-8
        with tempfile.TemporaryDirectory() as other:
            git(other, "init", "-q", "-b", "main")
            write(other, ".github/a.yml", "a\n")
            (Path(other) / "README.md").write_bytes(b"# T\n\nRequires Python 3.9 or later, 1 \x96 2.\n")
            git(other, "add", "-A")
            git(other, "update-index", "--add", "--cacheinfo", f"160000,{c1},vendor",
                "--add", "--cacheinfo", f"160000,{c1},.github/vendor")
            git(other, "commit", "-q", "-m", "c1")
            old = TestRepository(2, "test/other", "development", "Python", "HEAD", "README.md", Path(other))
            events = readme_history.build(old).events
            expect("README history with a submodule", [(e.change, e.path) for e in events], [("added", "README.md")])
            expect("README not in UTF-8", "1 \ufffd 2" in old.git("cat-file", "-p", events[0].blob), True)

        # Repair of version 1.2: README text that is UTF-16, or has bytes that cannot be read
            from readme_drift.repository import readme_text
            plain = "# T\n\nCaf\u00e9 `src/app.py`\n"
            expect("README in UTF-16", [readme_text(plain.encode(e)) == plain for e in ("utf-8", "utf-16")], [True, True])
            (Path(other) / "README.md").write_bytes("# T \u2013\n\nUse `docs/a.md`.\n".encode("utf-16"))
            git(other, "commit", "-q", "-m", "c2", "README.md")
            last = readme_history.build(old).events[-1]
            expect("UTF-16 README from the repository",
                   (old.readme(last.blob), old.read_file("HEAD", "README.md")), ("# T \u2013\n\nUse `docs/a.md`.\n",) * 2)

        # External links (step 8): outcome rules
        expect("link outcomes", [links.outcome_of(s) for s in (200, 404, 503, 403, 429, None)],
               ["ok", "failed", "failed", "undetermined", "undetermined", "failed"])

    total = COUNT[0]
    if FAILURES:
        print(f"{len(FAILURES)} of {total} tests failed:")
        for failure in FAILURES:
            print("  " + failure)
        sys.exit(1)
    print(f"All {total} tests passed.")


if __name__ == "__main__":
    main()
