"""The root README at every first-parent commit, following renames.

Rules
    1. Commits: the first-parent commits of the default branch (commit_info table),
       oldest first.
    2. The README at a commit is the root file whose name, ignoring case, is
       README with a Markdown extension (.md, .markdown, .mdown, .mkdn, .mkd).
       Its exact path is kept case-sensitively. If several qualify, .md is
       preferred, then the alphabetically first name, and the commit is flagged.
    3. A new README version exists when the README's path or Git blob identifier
       differs from that at the previous first-parent commit. Comparing blobs
       between consecutive first-parent commits is equivalent to diffing each
       commit, including merge commits, against its first parent.
    4. A change of path between consecutive versions is a rename of the same
       document; identity is the role "root README", not git --follow.
    5. Commits without a Markdown root README have no README version. A root
       README in another format (e.g. README.rst, README.org) is flagged.
    6. Commits at which GitHub would display .github/README instead of the root
       README are flagged, not excluded.

Each change event is one of: added, modified, renamed, renamed and modified,
removed. Events at merge commits are marked as arriving through a merge.
"""
import re
from dataclasses import dataclass, field

import git

MARKDOWN = (".md", ".markdown", ".mdown", ".mkdn", ".mkd")
README_NAME = re.compile(r"^readme(\.[A-Za-z0-9]+)?$", re.IGNORECASE)


@dataclass
class ReadmeEvent:
    commit: str
    position: int
    committed_at: str
    change: str            # added | modified | renamed | renamed and modified | removed
    path: str | None       # README path after the commit (None if removed)
    old_path: str | None
    blob: str | None
    via_merge: bool


@dataclass
class ReadmeHistory:
    repo_name: str
    commits: int
    events: list = field(default_factory=list)
    absent_commits: int = 0                       # no Markdown root README
    flags: dict = field(default_factory=dict)     # flag -> list of (position, commit)

    def flag(self, name, position, commit):
        self.flags.setdefault(name, []).append((position, commit))


def choose_readme(candidates):
    """Preferred Markdown README among root candidates: .md first, then by name."""
    return sorted(candidates, key=lambda n: (not n.lower().endswith(".md"), n))[0]


def build(repo):
    """README history of a repository (readme_drift.repository.Repository)."""
    g = git.Repo(repo.folder)
    commits = repo.first_parent_commits()
    history = ReadmeHistory(repo.name, len(commits))
    previous = (None, None)                       # (path, blob)
    for position, (sha, committed_at) in enumerate(commits, 1):
        commit = g.commit(sha)
        root = {entry.path: entry for entry in commit.tree}   # .name fails on a submodule
        readmes = [n for n in root if README_NAME.match(n) and root[n].type == "blob"]
        markdown = [n for n in readmes if n.lower().endswith(MARKDOWN)]
        if len(markdown) > 1:
            history.flag("several Markdown READMEs in the root", position, sha)
        if readmes and not markdown:
            history.flag("root README not in Markdown", position, sha)
        if ".github" in root and root[".github"].type == "tree":
            if any(README_NAME.match(e.path.rsplit("/", 1)[-1]) and e.type == "blob" for e in root[".github"]):
                history.flag("GitHub displays .github/README", position, sha)

        current = (None, None)
        if markdown:
            name = choose_readme(markdown)
            current = (name, root[name].hexsha)
        else:
            history.absent_commits += 1

        if current != previous:
            (old_path, old_blob), (path, blob) = previous, current
            if path is None:
                change = "removed"
            elif old_path is None:
                change = "added"
            elif path != old_path:
                change = "renamed" if blob == old_blob else "renamed and modified"
            else:
                change = "modified"
            history.events.append(ReadmeEvent(
                sha, position, committed_at, change, path, old_path, blob,
                via_merge=len(commit.parents) > 1))
        previous = current
    return history
