"""Check each instruction at every commit at which it is in the README.

When an instruction is checked
    At every commit of every span in which the instruction is in the README
    (claim.presence, one span per README version). Each check is labelled with
    what changed at that commit:
      - "readme": the first commit of the span (the README changed);
      - "evidence": the commit changes the evidence file, or a file inside it
        when the evidence is a folder;
      - "code": for kinds 2, 3 and 6, whose checks search the whole code, the
        commit changes the number of occurrences of the instruction's text in a
        non-documentation file (Git pickaxe, git log -S). The searched texts are
        the code name (each imported name; for a dotted name also its last part),
        the variable name, and each long option without its dashes and with
        underscores;
      - "both": the README and the evidence file; "readme and code": the README
        and only the code;
      - "none": nothing the instruction is known to depend on changed.
    The labels are used by drift.py: only "evidence" and "both" can attribute a
    drift event to a commit.

What is stored
    Every commit is checked, but a result is stored only when the commit has a
    label other than "none" or when its status differs from the last stored
    status. A commit that is not stored had the same status as the last stored
    check, so the drift events are exactly those of storing every check.

Files changed by a commit
    Each first-parent commit is compared with its first parent (merge commits
    included), with renames listed under both the old and the new path:
    git log --first-parent --diff-merges=first-parent --no-renames --name-only

Following the evidence file
    After every valid check the evidence file is looked up again at that commit,
    so that if the code element has moved to another file, later changes to the
    new file are watched. External instructions are not re-checked.
"""
import json
import re
import subprocess

from . import checks, evidence

_pickaxe = {}


def changed_files(repo):
    """{commit: set of paths changed compared with its first parent}."""
    out = subprocess.run(["git", "-C", str(repo.folder), "log", "--first-parent",
                          "--diff-merges=first-parent", "--no-renames", "--name-only",
                          "--format=@@%H", repo.head_commit],
                         capture_output=True, text=True, errors="replace", check=True).stdout
    changes, current = {}, None
    for line in out.splitlines():
        if line.startswith("@@"):
            current = line[2:]
            changes[current] = set()
        elif line and current:
            changes[current].add(line)
    return changes


def searched_texts(claim):
    """Texts whose number of occurrences in the code can change the check of a claim
    of kind 2, 3 or 6 (empty for the other kinds)."""
    kind, text = claim["claim_type"], claim["text"]
    if kind == 3:
        if claim.get("piece_kind") == "import":
            for pattern in checks.IMPORT_NAMES:
                m = pattern.match(text)
                if m:
                    return [n for n in (x.strip().split(" as ")[0].strip() for x in m.group(1).split(","))
                            if re.fullmatch(r"[A-Za-z_$][\w$]*", n)]
            return []
        name = re.sub(r"\(.*\)$", "", text).strip()
        last = name.rsplit(".", 1)[-1]
        return [name] + ([last] if last != name else []) if name else []
    if kind == 2:
        texts = []
        for option in (w.split("=")[0] for w in text.split() if w.startswith("--") and len(w) > 2):
            bare = option.lstrip("-")
            texts += [bare] + ([bare.replace("-", "_")] if "-" in bare else [])
        return texts
    if kind == 6:
        m = re.match(r"^(?:export\s+|set\s+|\$env:)?([A-Za-z_][A-Za-z0-9_]*)=", text)
        return [m.group(1) if m else text.strip()]
    return []


def pickaxe(repo, needle):
    """First-parent commits that change the number of occurrences of needle in a
    non-documentation file (compared with the first parent)."""
    key = (str(repo.folder), needle)
    if key not in _pickaxe:
        out = subprocess.run(["git", "-C", str(repo.folder), "log", "--first-parent",
                              "--diff-merges=first-parent", "--no-patch", "--format=%H", "-S", needle,
                              repo.head_commit, "--", ".", *checks.NOT_EVIDENCE],
                             capture_output=True, text=True, errors="replace", check=True).stdout
        _pickaxe[key] = set(out.split())
    return _pickaxe[key]


def replay_claim(repo, claim, commits, changes):
    """Stored check results of one claim: list of (commit, status, message, line, trigger).

    commits: first-parent SHAs in order (position 1 = commits[0]);
    changes: output of changed_files."""
    results = []
    watched = claim.get("evidence_file")
    code_changes = set()
    for needle in searched_texts(claim):
        code_changes |= pickaxe(repo, needle)
    last = None
    for start, end, line, path in claim["presence"]:
        c = dict(claim, readme_path=path)
        for position in range(start, end + 1):
            commit = commits[position - 1]
            readme_change = position == start
            changed = changes.get(commit, ())
            evidence_change = watched is not None and (
                watched in changed or any(f.startswith(watched + "/") for f in changed))
            code_change = commit in code_changes
            status, message = checks.check_instruction(repo, commit, c)
            if readme_change:
                trigger = "both" if evidence_change else ("readme and code" if code_change else "readme")
            elif evidence_change:
                trigger = "evidence"
            else:
                trigger = "code" if code_change else "none"
            if trigger == "none" and status == last:
                continue                    # same result as the last stored check
            results.append((commit, status, message, line, trigger))
            last = status
            if status == checks.VALID:
                found = evidence.find_evidence_at(repo, commit, c)
                if found:
                    watched = found
    return results


def replay(db, repo):
    """Check results of every internal claim of a repository:
    list of (fingerprint, commit, status, message, line, trigger)."""
    commits = [sha for (sha,) in db.execute(
        "SELECT sha FROM commit_info WHERE repo_id = ? ORDER BY position", (repo.repo_id,))]
    changes = changed_files(repo)
    rows = db.execute("SELECT fingerprint, claim_type, text, scope, piece_kind, readme_path, "
                      "evidence_file, presence FROM claim WHERE repo_id = ? AND scope = 'internal'",
                      (repo.repo_id,)).fetchall()
    results = []
    for fp, kind, text, scope, piece_kind, readme_path, evidence_file, presence in rows:
        claim = {"claim_type": kind, "text": text, "scope": scope, "piece_kind": piece_kind,
                 "readme_path": readme_path, "evidence_file": evidence_file,
                 "presence": json.loads(presence)}
        for commit, status, message, line, trigger in replay_claim(repo, claim, commits, changes):
            results.append((fp, commit, status, message, line, trigger))
    return results
