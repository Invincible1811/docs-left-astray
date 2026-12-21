"""Access to the sampled repositories and to their Git trees at any commit.

All file lookups use the Git object database (git ls-tree, git show), never the
working copy, so that paths are matched case-sensitively, as on GitHub, and the
state of the repository at any historical commit can be read without checkout.
Submodules appear in the tree as gitlink entries (mode 160000); their contents
are not part of the clone, so paths inside them are reported separately.
"""
import sqlite3
import subprocess
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

import git

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE = PROJECT_ROOT / "B - Collection" / "database" / "study.db"
CLONES = PROJECT_ROOT / "B - Collection" / "clones"


def readme_text(raw):
    """A README version as text: UTF-16 if it is marked as such, otherwise UTF-8.
    Bytes that cannot be read are replaced."""
    utf16 = raw[:2] in (b"\xff\xfe", b"\xfe\xff")
    return raw.decode("utf-16" if utf16 else "utf-8", errors="replace")


@dataclass(frozen=True)
class Repository:
    repo_id: int
    name: str
    sample_set: str
    language: str
    head_commit: str
    readme_path: str
    folder: Path

    def git(self, *args):
        """Run a git command in the clone and return its standard output."""
        return subprocess.run(["git", "-C", str(self.folder), *args],
                              capture_output=True, text=True, errors="replace", check=True).stdout

    def readme(self, blob):
        """Text of one README version, with line ends as \\n."""
        raw = subprocess.run(["git", "-C", str(self.folder), "cat-file", "-p", blob],
                             capture_output=True, check=True).stdout
        return readme_text(raw).replace("\r\n", "\n").replace("\r", "\n")

    def first_parent_commits(self):
        """(sha, committer date) of every first-parent commit, oldest first."""
        with sqlite3.connect(DATABASE) as db:
            return db.execute("SELECT sha, committed_at FROM commit_info "
                              "WHERE repo_id = ? ORDER BY position",
                              (self.repo_id,)).fetchall()

    @cached_property
    def repo(self):
        """One GitPython connection to the clone (a persistent git cat-file process)."""
        return git.Repo(self.folder)

    @lru_cache(maxsize=64)
    def tree(self, commit):
        """Entries of the full tree at a commit: {path: (mode, type)}."""
        out = subprocess.run(["git", "-C", str(self.folder), "ls-tree", "-r", "-t",
                              "-z", commit], capture_output=True, check=True).stdout
        entries = {}
        for record in out.decode("utf-8", errors="surrogateescape").split("\0"):
            if record:
                meta, path = record.split("\t", 1)
                mode, kind, _ = meta.split(" ")
                entries[path] = (mode, kind)
        return entries

    @lru_cache(maxsize=4096)
    def submodules(self, commit):
        """Paths of the submodules (gitlinks) at a commit, from .gitmodules."""
        text = self.read_file(commit, ".gitmodules") or ""
        paths = set()
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("path") and "=" in line:
                paths.add(line.split("=", 1)[1].strip().strip("/"))
        return frozenset(paths)

    def _entry(self, commit, path):
        try:
            return self.repo.commit(commit).tree[path]
        except (KeyError, ValueError):
            return None

    def path_status(self, commit, path):
        """'file', 'folder', 'in submodule' or 'missing' (case-sensitive)."""
        path = path.strip("/")
        if not path:
            return "folder"
        entry = self._entry(commit, path)
        if entry is not None:
            if entry.type == "blob":
                return "file"
            if entry.type == "tree":
                return "folder"
            return "in submodule"                    # the submodule entry itself
        if any(path == s or path.startswith(s + "/") for s in self.submodules(commit)):
            return "in submodule"
        return "missing"

    def read_file(self, commit, path):
        """Contents of a file at a commit, or None if it does not exist."""
        entry = self._entry(commit, path.strip("/"))
        if entry is None or entry.type != "blob":
            return None
        raw = entry.data_stream.read()
        if path.strip("/").lower().startswith("readme") and "/" not in path.strip("/"):   # README in the root
            return readme_text(raw)
        return raw.decode("utf-8", errors="replace")


def load(sample_set=None, name=None):
    """Repositories from the study database, in sample order."""
    query = ("SELECT repo_id, name, sample_set, language, head_commit, readme_path, "
             "clone_folder FROM repository WHERE (? IS NULL OR sample_set = ?) "
             "AND (? IS NULL OR name = ?) ORDER BY sample_order")
    with sqlite3.connect(DATABASE) as db:
        rows = db.execute(query, (sample_set, sample_set, name, name)).fetchall()
    return [Repository(*row[:6], folder=CLONES / row[6]) for row in rows]
