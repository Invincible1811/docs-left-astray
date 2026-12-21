"""Find the evidence file of each instruction: the file that makes it true.

The evidence file is looked up at the commit where the instruction first appears
(when the README was written to match the code); if none is found there, at the
last commit where it appears. It is the file whose changes trigger a re-check in
replay.py. External instructions have no evidence file.

Evidence file per kind
    1 install and build     the package.json defining the script, the Makefile
                            defining the target, the manifest declaring the package,
                            or the requirements file
    2 command-line usage    the code file whose argument parser defines the first
                            long option; without options, the manifest declaring the
                            command or the script
    3 code names            the code file defining the name, or the module file of
                            that name; for imports, the file defining the first
                            imported name that is defined
    4 paths                 the path itself
    5 versions              the manifest declaring the version, or else the version
                            file pinning it
    6 environment variables the code file reading the variable, or the example
                            environment file listing it
    7 internal links        the link target
"""
import json
import re

from . import checks as K


def _install_evidence(repo, commit, text):
    words = text.split()
    if words and words[0] == "sudo":
        words = words[1:]
    if not words:
        return None
    first, rest = words[0].lower(), words[1:]
    if first in ("npm", "yarn", "pnpm", "bun"):
        sub = rest[0] if rest else "install"
        script = (rest[1] if len(rest) > 1 else None) if sub == "run" else sub
        for path in K.manifests(repo, commit, "package.json"):
            try:
                scripts = json.loads(repo.read_file(commit, path) or "{}").get("scripts", {})
            except ValueError:
                continue
            if sub in ("install", "i", "ci", "add") or (isinstance(scripts, dict) and script in scripts):
                return path
        return None
    if first == "make":
        target = next((w for w in rest if not w.startswith("-") and "=" not in w), None)
        for path in [p for p in repo.tree(commit) if p.rsplit("/", 1)[-1] in ("Makefile", "makefile", "GNUmakefile")]:
            if not target or re.search(r"^" + re.escape(target) + r"\s*:", repo.read_file(commit, path) or "", re.M):
                return path
        return None
    for flag in ("-r", "--requirement"):
        if flag in rest and rest.index(flag) + 1 < len(rest):
            path = rest[rest.index(flag) + 1]
            return path if repo.path_status(commit, path) == "file" else None
    for root in ("pyproject.toml", "setup.py", "setup.cfg"):
        if repo.path_status(commit, root) == "file":
            return root
    return None


def _cli_evidence(repo, commit, text):
    words = text.split()
    for option in (w.split("=")[0] for w in words if w.startswith("--") and len(w) > 2):
        path = K.option_found(repo, commit, option)
        if path:
            return path
    if not words or words[0].startswith("-"):
        return None
    first = words[0].lower()
    if first in ("python", "python3", "py", "node", "deno", "bun", "ts-node") and len(words) > 1 \
            and words[1] != "-m":
        script = words[1][2:] if words[1].startswith("./") else words[1]
        return script if repo.path_status(commit, script) == "file" else None
    if first.startswith("./"):
        return words[0][2:] if repo.path_status(commit, words[0][2:]) == "file" else None
    name = words[1].lower() if first in ("npx", "pnpx", "bunx", "uvx", "pipx") and len(words) > 1 else first
    for manifest in ("package.json", "pyproject.toml", "setup.py", "setup.cfg"):
        for path in K.manifests(repo, commit, manifest):
            if re.search(r"""['"]?""" + re.escape(name) + r"""['"]?\s*[:=]""", repo.read_file(commit, path) or ""):
                return path
    return None


def _code_name_evidence(repo, commit, text, piece_kind):
    if piece_kind == "import":
        for name in K.imported_names(text):
            path = K.definition_file(repo, commit, name)
            if path:
                return path
        return None
    name = re.sub(r"\(.*\)$", "", text).strip()
    return K.definition_file(repo, commit, name) if name else None


def _path_evidence(repo, commit, text):
    path = text.strip().strip("'\"`")
    if path.startswith("cd "):
        path = path[3:].strip()
    path = re.sub(r"^\./", "", path).rstrip("/")
    if not path or any(c in path for c in "*?$[]{}"):
        return None
    if repo.path_status(commit, path) in ("file", "folder"):
        return path
    ending = "/" + path
    return next((p for p in repo.tree(commit) if p.endswith(ending)), None)


def _version_evidence(repo, commit, text):
    m = re.search(r"\b(python|node(?:\.js)?|nodejs|npm)\b", text, re.IGNORECASE)
    if not m:
        return None
    tool = m.group(1).lower()
    return K.declared_version(repo, commit, "python" if tool == "python" else tool)[1] or \
        K.pinned_version(repo, commit, tool)[1]


def _variable_evidence(repo, commit, text):
    m = re.match(r"^(?:export\s+|set\s+|\$env:)?([A-Za-z_][A-Za-z0-9_]*)=", text)
    name = m.group(1) if m else text.strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or name.upper() in K.SYSTEM_VARIABLES:
        return None
    return K.variable_read(repo, commit, name)


def _link_evidence(repo, commit, target, readme_path):
    resolved = K.resolve_link(repo, target, readme_path)
    if resolved and repo.path_status(commit, resolved[0]) in ("file", "folder"):
        return resolved[0]
    return None


def find_evidence_at(repo, commit, claim):
    kind, text = claim["claim_type"], claim["text"]
    if kind == 1:
        return _install_evidence(repo, commit, text)
    if kind == 2:
        return _cli_evidence(repo, commit, text)
    if kind == 3:
        return _code_name_evidence(repo, commit, text, claim.get("piece_kind", ""))
    if kind == 4:
        return _path_evidence(repo, commit, text)
    if kind == 5:
        return _version_evidence(repo, commit, text)
    if kind == 6:
        return _variable_evidence(repo, commit, text)
    if kind == 7:
        return _link_evidence(repo, commit, text, claim.get("readme_path") or "README.md")
    return None


def find_evidence(repo, claim):
    """Evidence file of a claim, or None (external claims, or nothing found)."""
    if claim["scope"] == "external":
        return None
    for commit in (claim["first_seen_commit"], claim["last_seen_commit"]):
        if commit:
            path = find_evidence_at(repo, commit, claim)
            if path:
                return path
    return None
