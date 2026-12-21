"""Spot checkable instructions (claims) in README pieces and assign one of seven kinds.

Kinds
    1 install and build commands   2 command-line usage   3 code names
    4 file and folder paths        5 version requirements  6 environment variables
    7 links

Rules (first matching rule wins; a piece that matches no rule is not a claim)
    Commands (from shell blocks)
        - VAR=value, export VAR=..., set VAR=..., $env:VAR=...            -> kind 6
        - package managers and build tools: pip, uv, poetry, conda, npm,
          yarn, pnpm, bun, make, cargo, go, python setup.py ...            -> kind 1
        - the project's own commands (console scripts, package.json bin,
          python -m <project module>, npx <project bin>), and running a
          script of the repository (python tool.py, node bin/cli.js, ./run.sh) -> kind 2
        - cd <folder>                                                     -> kind 4
        - system package managers (brew, apt, choco, winget)              -> kind 1, external
        - any other command (git, curl, docker, ...)                      -> not a claim
    Inline code
        - an option (-v, --out)                                           -> kind 2
        - an upper-case name with an environment-variable context or a
          typical suffix (_KEY, _TOKEN, _URL, ...)                         -> kind 6
        - a version requirement (python>=3.9, node 18+)                   -> kind 5
        - a command (pip install x, npm run build, mytool sub)            -> as for commands
        - a file or folder path (contains / or a file extension)          -> kind 4
        - a code name matching the patterns of Tan et al. (2024, Table 1):
          CamelCase, snake_case, dotted names, calls f(), __dunder__       -> kind 3
    Code blocks in Python, JavaScript or TypeScript
        - import statements (import x, from x import y, import {y} from 'x',
          require('x'))                                                    -> kind 3
    Links (images and badges excluded)
        - relative targets, anchors (#heading) and links to the
          repository's own GitHub pages                                    -> kind 7, internal
        - other web links                                                 -> kind 7, external
    Prose (README text outside code)
        - "requires/supports/minimum ... Python|Node|npm ... <version>"   -> kind 5

Placeholders are not claims: angle-bracket or brace placeholders (<your-token>,
{name}), YOUR_..., xxx, path/to/..., example.com, foo/bar, ellipses (...).

Scope
    internal when the claim concerns the repository itself (its files, its own
    packages and commands, its modules); external for third-party packages,
    modules and tools, absolute system paths and web links. Project package,
    module and command names are read from the manifests at the snapshot commit
    (pyproject.toml, setup.py, setup.cfg, package.json).

Identity over time
    A claim is identified by the fingerprint of its piece, so it is recognised
    in later README versions when its line moves. first_seen_commit is the
    commit of the first README version containing it; last_seen_commit is the
    last first-parent commit at which it is still in the README. presence lists
    every span of first-parent positions in which the claim is in the README,
    one span per README version, with its line and section, so that a claim
    removed and later restored has a gap.
"""
import hashlib
import json
import re
import tomllib
from dataclasses import dataclass

PACKAGE_TOOLS = {"pip", "pip3", "pipx", "uv", "poetry", "conda", "mamba", "pdm", "hatch",
                 "npm", "yarn", "pnpm", "bun", "cargo", "go", "make", "gradle", "mvn"}
SYSTEM_TOOLS = {"brew", "apt", "apt-get", "choco", "winget", "scoop", "yum", "dnf", "pacman", "snap"}
ENV_SUFFIX = re.compile(r"_(KEY|TOKEN|SECRET|URL|URI|HOST|PORT|PATH|DIR|HOME|ID|USER|PASSWORD|"
                        r"ENDPOINT|REGION|MODE|LEVEL|ENV|CONFIG|DSN)$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$|^[A-Z]{3,}$")
ENV_CONTEXT = re.compile(r"environment|env var|\.env\b|export\b|variable", re.IGNORECASE)
ASSIGNMENT = re.compile(r"^(export\s+|set\s+|\$env:)?([A-Za-z_][A-Za-z0-9_]*)=")
VERSION_INLINE = re.compile(r"^(python|node|nodejs|npm|go|rust|java)\s*(>=|=>|>|==|~=|\^|@)?\s*v?\d+(\.\d+)*\+?$",
                            re.IGNORECASE)
VERSION_PROSE = re.compile(
    r"\b(requires?|required|requirements?|supports?|minimum|at least|compatible with|tested (?:on|with)|"
    r"works with)\b[^.\n]{0,40}?\b(Python|Node(?:\.js)?|npm|Go|Rust|Java)\s*(?:version\s*)?"
    r"(>=|=>|>|==|~=|\^)?\s*v?(\d+(?:\.\d+)*)\s*(\+|or (?:later|higher|newer|above))?", re.IGNORECASE)
FILE_EXTENSIONS = ("py|js|mjs|cjs|ts|tsx|jsx|json|jsonc|md|mdx|rst|txt|yaml|yml|toml|ini|cfg|conf|env|"
                   "sh|bash|ps1|bat|cmd|lock|xml|csv|html|css|scss|db|sqlite|sql|ipynb|png|svg|"
                   "jpg|gif|pdf|zip|whl|tar|gz|dockerfile|example|sample|template|log|pem|key")
PATH_LIKE = re.compile(r"^(\.{0,2}/)?[\w.@~+-]+(/[\w.@+-]*)+/?$|^\.?[\w.-]*\.(" + FILE_EXTENSIONS + r")$",
                       re.IGNORECASE)
CODE_NAME = [re.compile(p) for p in (
    r"^[A-Za-z_][\w]*(\.[A-Za-z_]\w*)+(\(.*\))?$",          # dotted name, module.attr, obj.method()
    r"^[A-Za-z_]\w*\(.*\)$",                                 # call f(x)
    r"^[a-z]+_[a-z0-9_]+$",                                  # snake_case
    r"^[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*$",                    # CamelCase
    r"^[a-z]+[A-Z][A-Za-z0-9]*$",                            # camelCase
    r"^__\w+__$",                                            # __dunder__
)]
PLACEHOLDER = re.compile(r"<[^>]+>|\{[^}]*\}|\bYOUR[A-Z_]*|\byour[-_]|xxx|path/to|example\.(com|org)|"
                         r"\bfoo\b|\bbar\b|\.\.\.|…", re.IGNORECASE)
NOT_A_NAME = re.compile(r"^(application|text|image|audio|video|multipart|font)/[\w.+-]+$|"   # media types
                        r"^\.[A-Za-z0-9]+$|"                                                      # bare extension
                        r"^v?\d+(\.[\dxX*]+)+$|^v?[xX](\.[xXyYzZ])+$|^v[xX]\.[yY]\.[zZ]$",      # versions
                        re.IGNORECASE)
PY_IMPORT = re.compile(r"^\s*(from\s+([\w.]+)\s+import\s+.+|import\s+([\w.]+(\s*,\s*[\w.]+)*)(\s+as\s+\w+)?)\s*$")
JS_IMPORT = re.compile(r"""^\s*(import\s.+?\sfrom\s+['"]([^'"]+)['"]|import\s+['"]([^'"]+)['"]|"""
                       r""".*\brequire\(\s*['"]([^'"]+)['"]\s*\))""")
CODE_LANGUAGES = {"python": "py", "py": "py", "python3": "py", "javascript": "js", "js": "js",
                  "jsx": "js", "typescript": "js", "ts": "js", "tsx": "js", "mjs": "js"}


@dataclass
class Claim:
    claim_type: int
    text: str
    scope: str
    readme_line: int
    readme_section: str
    fingerprint: str
    piece_kind: str


# ---------- project facts at the snapshot commit ------------------------------------------
@dataclass
class Project:
    packages: set        # distribution or npm package names (lower case)
    commands: set        # console scripts and package.json bin names (lower case)
    modules: set         # top-level Python packages and modules (lower case)


def project_facts(repo, commit):
    packages, commands, modules = {repo.name.split("/")[1].lower()}, set(), set()
    tree = repo.tree(commit)
    for path in tree:
        if "node_modules/" in path or tree[path][1] != "blob":
            continue
        name = path.rsplit("/", 1)[-1]
        if name in ("pyproject.toml", "package.json", "setup.cfg", "setup.py"):
            text = repo.read_file(commit, path) or ""
            if name == "package.json":
                try:
                    data = json.loads(text)
                except ValueError:
                    continue
                if isinstance(data.get("name"), str):
                    packages.add(data["name"].lower())
                    packages.add(data["name"].split("/")[-1].lower())
                binary = data.get("bin")
                if isinstance(binary, str) and data.get("name"):
                    commands.add(data["name"].split("/")[-1].lower())
                elif isinstance(binary, dict):
                    commands.update(k.lower() for k in binary)
            elif name == "pyproject.toml":
                try:
                    data = tomllib.loads(text)
                except tomllib.TOMLDecodeError:
                    continue
                project = data.get("project", {})
                poetry = data.get("tool", {}).get("poetry", {})
                for source in (project, poetry):
                    if isinstance(source.get("name"), str):
                        packages.add(source["name"].lower())
                    scripts = source.get("scripts", {})
                    if isinstance(scripts, dict):
                        commands.update(k.lower() for k in scripts)
            else:                                  # setup.py, setup.cfg
                for m in re.finditer(r"""name\s*[=:]\s*['"]?([A-Za-z0-9_.-]+)""", text):
                    packages.add(m.group(1).lower())
                    break
                for m in re.finditer(r"""['"]?([A-Za-z0-9_.-]+)\s*=\s*[\w.]+:\w+""", text):
                    commands.add(m.group(1).lower())
        if path.endswith("/__init__.py"):
            parts = path.split("/")
            top = parts[1] if parts[0] in ("src", "lib") and len(parts) > 2 else parts[0]
            modules.add(top.lower())
        elif path.endswith(".py") and "/" not in path:
            modules.add(path[:-3].lower())
    packages |= {p.replace("-", "_") for p in packages}
    return Project(packages, commands, modules)


# ---------- classification ----------------------------------------------------------------
def _placeholder(text):
    return bool(PLACEHOLDER.search(text))


def _command_kind(words, project):
    """(kind, scope) of a command given as a list of words, or None."""
    if not words:
        return None
    first = words[0].lower()
    if first == "sudo" and len(words) > 1:
        words, first = words[1:], words[1].lower()
    if first in SYSTEM_TOOLS:
        return 1, "external"
    if first in PACKAGE_TOOLS or (first in ("python", "python3", "py") and len(words) > 2
                                  and words[1] == "-m" and words[2] in ("pip", "build", "venv")):
        verbs = ("install", "i", "add", "ci", "sync", "link")
        verb = next((n for n, w in enumerate(words) if w.lower() in verbs), None)
        after = words[verb + 1:] if verb is not None else []
        names = [re.sub(r"(?<=.)@[^/]*$", "", w.lower()).split("==")[0].split(">=")[0].split("[")[0]
                 for w in after if not w.startswith("-")]
        if first in ("yarn", "pnpm") and len(words) > 1 and words[1] in ("global", "dlx", "create"):
            return 1, "external"
        if first in ("yarn", "pnpm", "bun") and len(words) > 1 and words[1] not in \
                ("add", "install", "i", "global", "dlx", "create", "init", "remove", "x"):
            return 1, "internal"                  # yarn <script>, pnpm <script>
        if any(w in ("-r", "--requirement", "-c", "--constraint") for w in after):
            return 1, "internal"                  # pip install -r requirements.txt
        if not names or any(n in (".", "-e") or n in project.packages for n in names):
            return 1, "internal"
        if first in ("npm", "yarn", "pnpm", "bun") and len(words) > 1 and words[1] in ("run", "test", "start", "build"):
            return 1, "internal"
        if first == "make":
            return 1, "internal"
        return 1, "external"
    if first in ("python", "python3", "py", "node", "deno", "bun", "ts-node") and len(words) > 1:
        target = words[2] if words[1] == "-m" and len(words) > 2 else words[1]
        if words[1] == "-m":
            root = target.split(".")[0].lower()
            return (2, "internal") if root in project.modules or root in project.packages else None
        if re.search(r"\.(py|js|mjs|cjs|ts)$", target):
            return 2, "internal"
        return None
    if first in ("npx", "pnpx", "bunx", "uvx", "pipx") and len(words) > 1:
        name = re.sub(r"(?<=.)@[^/]*$", "", words[1].lower())
        return (2, "internal") if name in project.commands or name in project.packages else None
    if first.startswith("./") or first.startswith("bin/") or first.startswith("scripts/"):
        return 2, "internal"
    if first in project.commands or first in project.packages:
        return 2, "internal"
    if first == "cd" and len(words) > 1 and not words[1].startswith(("~", "/", "$", "..")) and words[1] != "-":
        return 4, "internal"
    return None


def classify(piece, project):
    """(kind, scope) of one README piece, or None if it is not a claim."""
    kind, text = piece["kind"], piece["text"].strip()
    if kind == "code block" or not text or _placeholder(text):
        return None
    if kind == "link":
        if piece["is_image"]:
            return None
        target = piece["target"]
        own = f"https://github.com/{project_repo_name(piece)}".lower()
        if target.lower().startswith(own + "/") or target.lower().rstrip("/") == own:
            return 7, "internal"
        if target.startswith(("http://", "https://")):
            return 7, "external"
        if target.startswith(("mailto:", "tel:")) or not target:
            return None
        return 7, "internal"
    if kind == "command":
        if ASSIGNMENT.match(text):
            return 6, "internal"
        return _command_kind(text.split(), project)
    # inline code
    if re.match(r"^--?[A-Za-z][\w.-]*(=\S*)?$", text):
        return 2, "internal"
    if ENV_NAME.match(text) and (ENV_SUFFIX.search(text) or ENV_CONTEXT.search(piece["sentence"])):
        return 6, "internal"
    if VERSION_INLINE.match(text):
        return 5, "internal"
    words = text.split()
    if len(words) > 1:
        return _command_kind(words, project)
    if text.startswith(("http://", "https://", "@")) or NOT_A_NAME.match(text):
        return None
    if PATH_LIKE.match(text):
        if text.startswith(("/", "~")):
            return 4, "external"
        return 4, "internal"
    if any(p.match(text) for p in CODE_NAME):
        return 3, "internal"
    return None


def project_repo_name(piece):
    return piece["repo_name"]


def import_claims(piece, project):
    """Kind-3 claims from import statements in a Python or JavaScript code block."""
    language = CODE_LANGUAGES.get(piece["language"].lower())
    if not language:
        return []
    found = []
    for offset, line in enumerate(piece["text"].splitlines()):
        if language == "py":
            m = PY_IMPORT.match(line)
            module = m and (m.group(2) or m.group(3).split(",")[0].strip())
        else:
            m = JS_IMPORT.match(line)
            module = m and (m.group(2) or m.group(3) or m.group(4))
        if not m or not module or module.startswith("."):
            continue
        root = module.split("/")[0] if not module.startswith("@") else "/".join(module.split("/")[:2])
        root = root.split(".")[0].lower()
        internal = root in project.modules or root in project.packages
        found.append((line.strip(), piece["line_start"] + offset, "internal" if internal else "external"))
    return found


def prose_versions(text, project):
    """Kind-5 claims from README prose outside code blocks."""
    found, in_fence = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s{0,3}(```|~~~)", line):
            in_fence = not in_fence
            continue
        if in_fence or line.startswith("    "):
            continue
        clean = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[!\[.*?\]\(.*?\)\]\(.*?\)|<[^>]+>", " ", line)
        for m in VERSION_PROSE.finditer(clean):
            found.append((m.group(0).strip(), number))
    return found


def _fingerprint(kind, text, n):
    normalised = re.sub(r"\s+", " ", text).strip()
    return hashlib.sha1(f"claim|{kind}|{normalised}|{n}".encode()).hexdigest()[:16]


# ---------- building claims over the README history ----------------------------------------
def build_claims(db, repo):
    """Claims of one repository over all its README versions, keyed by fingerprint."""
    project = project_facts(repo, repo.head_commit)
    positions = dict(db.execute("SELECT sha, position FROM commit_info WHERE repo_id = ?",
                                (repo.repo_id,)).fetchall())
    by_position = {p: s for s, p in positions.items()}
    last_position = max(by_position)
    versions = db.execute("SELECT commit_sha, position, path, blob FROM readme_version "
                          "WHERE repo_id = ? ORDER BY position", (repo.repo_id,)).fetchall()
    claims, seen_in = {}, {}
    for index, (sha, position, path, blob) in enumerate(versions):
        end = versions[index + 1][1] - 1 if index + 1 < len(versions) else last_position
        if blob is None:
            continue
        rows = db.execute("SELECT kind, text, line_start, section, language, sentence, target, "
                          "is_image, fingerprint FROM readme_piece WHERE repo_id = ? AND blob = ? "
                          "ORDER BY piece_no", (repo.repo_id, blob)).fetchall()
        current, import_counts = [], {}
        for kind, text, line, section, language, sentence, target, is_image, fp in rows:
            piece = {"kind": kind, "text": text, "line_start": line, "section": section,
                     "language": language, "sentence": sentence, "target": target,
                     "is_image": is_image, "repo_name": repo.name}
            if kind == "code block":
                for stmt, stmt_line, scope in import_claims(piece, project):
                    import_counts[stmt] = import_counts.get(stmt, 0) + 1
                    current.append((_fingerprint(3, stmt, import_counts[stmt]), 3, stmt, scope,
                                    stmt_line, section, "import"))
                continue
            result = classify(piece, project)
            if result:
                current.append((fp, result[0], text if kind != "link" else target,
                                result[1], line, section, kind))
        readme_text = repo.readme(blob)
        counts = {}
        for phrase, line in prose_versions(readme_text, project):
            counts[phrase] = counts.get(phrase, 0) + 1
            current.append((_fingerprint(5, phrase, counts[phrase]), 5, phrase, "internal",
                            line, "", "prose"))
        for fp, kind, text, scope, line, section, piece_kind in current:
            if fp not in claims:
                claims[fp] = {"claim_type": kind, "text": text, "scope": scope, "piece_kind": piece_kind,
                              "readme_path": path, "first_seen_commit": sha, "presence": []}
            claims[fp].update(readme_line=line, readme_section=section, readme_path=path,
                              last_seen_commit=by_position[end])
            claims[fp]["presence"].append([position, end, line, path])
    return claims
