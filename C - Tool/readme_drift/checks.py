"""Check one instruction against the repository at one commit.

Every check reads the repository through Git at the given commit (never the
working copy), executes nothing and uses no network. It returns a status
(valid, invalid or not checkable) and an evidence message that names the file
and the commit.

Checks per kind
    1 install and build
        npm/yarn/pnpm/bun script         the script is defined in a package.json
        npm/yarn/pnpm install, add       the named package is the project's package
                                         (package.json name); without a name, a
                                         package.json exists
        make <target>                    the target is defined in a Makefile
        pip/uv/poetry/pdm install        the named package is the project's package
                                         (pyproject.toml, setup.py, setup.cfg); "." or
                                         "-e ." needs a root manifest; -r <file> needs
                                         the file
        python setup.py ...              setup.py exists
    2 command-line usage
        the command is one of the project's commands (console scripts, package.json
        bin) or an existing script file; every long option (--name) is defined in
        an argument parser (Table 4): it is a positional string argument of a
        definition call (argparse add_argument, click.option, typer.Option,
        commander .option/.requiredOption, yargs .option/.options, including
        yargs aliases) in a code file that imports argparse, click, typer,
        commander or yargs; in a file that imports typer, a function parameter
        out_dir also defines --out-dir; --help is defined by every supported
        parser, --version by commander .version() and click.version_option;
        an option that occurs in the code (outside comments) but is not defined
        by a supported parser (hand-written parsing, other languages, help
        text only): not checkable; an option that occurs nowhere in the code:
        invalid
    3 code names
        the function, class or module exists (Table 4): the name (without call
        arguments; for a dotted name, its last part) is defined in a Python,
        JavaScript or TypeScript file of the project, read with tree-sitter
        (def, class, assignment, function, class, method, field, variable,
        object property, interface, type, enum, export), or a module of that
        name exists (name.py, name/__init__.py, name.js/.ts, name.vue/.svelte,
        name/index.*);
        for import statements, every imported name; a name that occurs in the
        source code (outside comments) but is not defined there (a library or
        language name, a definition in another language, or one created at run
        time): not checkable; a name that occurs nowhere in the source code:
        invalid
    4 file and folder paths
        the path exists in the Git tree with exact case; a path given relative to a
        subfolder is accepted if exactly that path ends some path in the tree;
        a moved file is invalid; inside a submodule: not checkable; a missing
        owner/name form (one slash or more, no file extension, no trailing slash)
        that is the repository's own name or a quoted string in the code: not
        checkable, since it is a name rather than a path
    5 version requirements
        the stated minimum version agrees with requires-python / python_requires
        (Python) or engines.node / engines.npm (Node.js) at the stated precision;
        without such a declaration, with the version file of the tool
        (.python-version, runtime.txt, Pipfile python_version; .nvmrc,
        .node-version), whose pinned version must be at least the stated one;
        without either: not checkable
    6 environment variables
        the code reads the variable (Table 4): the name occurs, outside comments,
        on a line of a code file that reads the environment (os.environ, getenv,
        process.env, import.meta.env, Deno.env, sys.env, env::var,
        System.getenv, ENV[...]; $NAME or ${NAME} in a shell script), or an
        example environment file (.env.example, .env.sample, .env.template, ...)
        lists it as NAME=; a name that occurs in a non-documentation file but is
        not read in one of these ways (read through a constant or a
        configuration library, or only mentioned): not checkable; a name that
        occurs nowhere: invalid; well-known system variables (PATH,
        JAVA_HOME, ...) are not checkable
    7 internal links
        the target file exists; a heading anchor exists in the target (GitHub
        heading slugs); links to the repository's own GitHub pages are resolved to
        paths; other own pages (issues, releases, wiki): not checkable
External instructions are not checkable here (external links: links.py).
Documentation files (*.md, *.mdx, *.rst, *.txt, docs/, CHANGELOG) are never
used as evidence.
"""
import json
import re
import subprocess
import tomllib
from functools import lru_cache
from urllib.parse import unquote, urlsplit

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Parser

from .claims import project_facts

VALID, INVALID, NOT_CHECKABLE = "valid", "invalid", "not checkable"
CODE_LANGUAGES = {".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
                  ".jsx": "javascript", ".ts": "typescript", ".tsx": "tsx"}
CODE_GLOBS = ["*.py", "*.js", "*.mjs", "*.cjs", "*.jsx", "*.ts", "*.tsx",
              "*.go", "*.rs", "*.java", "*.kt", "*.sh"]    # other languages: searched without comment removal
NOT_EVIDENCE = [":(exclude)*.md", ":(exclude)*.mdx", ":(exclude)*.rst", ":(exclude)*.txt",
                ":(exclude)docs/**", ":(exclude)**/docs/**", ":(exclude)CHANGELOG*",
                ":(exclude)**/node_modules/**"]
SYSTEM_VARIABLES = {"PATH", "HOME", "USER", "SHELL", "LANG", "LC_ALL", "TERM", "TMPDIR",
                    "JAVA_HOME", "GRAALVM_HOME", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV",
                    "NODE_OPTIONS", "NODE_PATH", "GOPATH", "GOROOT", "ANDROID_HOME",
                    "ANDROID_SDK_ROOT", "CC", "CXX", "CFLAGS", "LDFLAGS", "NO_PROXY",
                    "HTTP_PROXY", "HTTPS_PROXY", "DISPLAY", "EDITOR"}
PARSERS = {
    "python": Parser(Language(tree_sitter_python.language())),
    "javascript": Parser(Language(tree_sitter_javascript.language())),
    "typescript": Parser(Language(tree_sitter_typescript.language_typescript())),
    "tsx": Parser(Language(tree_sitter_typescript.language_tsx())),
}


def short(commit):
    return commit[:7]


# ---------- searching the repository at a commit -------------------------------------------
def _git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo.folder), *args], capture_output=True)
    return result.stdout.decode("utf-8", errors="replace") if result.returncode == 0 else ""


@lru_cache(maxsize=4096)
def _without_comments(repo, commit, path):
    """Source text of a code file with its comments blanked out (tree-sitter)."""
    raw = (repo.read_file(commit, path) or "").encode("utf-8")
    language = CODE_LANGUAGES.get("." + path.rsplit(".", 1)[-1].lower())
    if not language:
        return raw.decode("utf-8", errors="replace")
    tree = PARSERS[language].parse(raw)
    text, stack = bytearray(raw), [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type == "comment":
            text[node.start_byte:node.end_byte] = b" " * (node.end_byte - node.start_byte)
        else:
            stack.extend(node.children)
    return bytes(text).decode("utf-8", errors="replace")


_HINT = {"path": None}        # evidence file of the claim being checked (set by check_instruction)


def occurs(repo, commit, needle, pattern=None, code_only=False):
    """First non-documentation file containing needle (outside comments in code), or None.
    The claim's known evidence file is examined first; the whole repository is searched
    only if the needle is not found there."""
    regex = pattern or re.compile(r"(?<![\w$])" + re.escape(needle) + r"(?![\w$])")
    hint = _HINT["path"]
    if hint and (not code_only or any(hint.endswith(g[1:]) for g in CODE_GLOBS)) \
            and not hint.lower().endswith((".md", ".mdx", ".rst", ".txt")) \
            and repo.path_status(commit, hint) == "file":
        if needle in (repo.read_file(commit, hint) or "") and \
                regex.search(_without_comments(repo, commit, hint)):
            return hint
    globs = CODE_GLOBS if code_only else ["."]
    out = _git(repo, "grep", "-l", "-I", "-F", "-e", needle, commit, "--", *globs, *NOT_EVIDENCE)
    for line in out.splitlines():
        path = line.split(":", 1)[1]
        if regex.search(_without_comments(repo, commit, path)):
            return path
    return None


_facts = {}


def facts(repo, commit):
    key = (repo.repo_id, commit)
    if key not in _facts:
        _facts[key] = project_facts(repo, commit)
    return _facts[key]


def manifests(repo, commit, name):
    """Paths of manifests with this file name at the commit (root first, no node_modules)."""
    paths = [p for p, (_, kind) in repo.tree(commit).items()
             if kind == "blob" and p.rsplit("/", 1)[-1] == name and "node_modules/" not in p]
    return sorted(paths, key=lambda p: (p.count("/"), p))


# ---------- kind 1: install and build commands ---------------------------------------------
def check_install(repo, commit, text):
    words = text.split()
    if words and words[0] == "sudo":
        words = words[1:]
    if not words:
        return NOT_CHECKABLE, "empty command"
    first, rest = words[0].lower(), words[1:]
    if first in ("npm", "yarn", "pnpm", "bun"):
        sub = rest[0] if rest else ("install" if first != "npm" else "")
        if sub in ("install", "i", "ci", "add"):
            names = [w for w in rest[1:] if not w.startswith("-")]
            if not names:
                found = manifests(repo, commit, "package.json")
                return ((VALID, f"package.json at {short(commit)}") if found else
                        (INVALID, f"no package.json at {short(commit)}"))
            packages = facts(repo, commit).packages
            for name in names:
                bare = re.sub(r"(?<=.)@[^/]*$", "", name.lower())
                if bare not in packages:
                    return INVALID, f"package '{bare}' is not declared in any package.json at {short(commit)}"
            return VALID, f"package declared in package.json at {short(commit)}"
        script = (rest[1] if len(rest) > 1 else None) if sub == "run" else sub
        if not script or (first == "npm" and sub not in ("run", "test", "start", "stop", "restart")):
            return NOT_CHECKABLE, "no script name"
        for path in manifests(repo, commit, "package.json"):
            try:
                scripts = json.loads(repo.read_file(commit, path) or "{}").get("scripts", {})
            except ValueError:
                continue
            if isinstance(scripts, dict) and script in scripts:
                return VALID, f"script '{script}' defined in {path} at {short(commit)}"
        return INVALID, f"script '{script}' not defined in any package.json at {short(commit)}"
    if first == "make":
        target = next((w for w in rest if not w.startswith("-") and "=" not in w), None)
        makefiles = [p for p in repo.tree(commit) if p.rsplit("/", 1)[-1] in ("Makefile", "makefile", "GNUmakefile")]
        if not makefiles:
            return INVALID, f"no Makefile at {short(commit)}"
        if not target:
            return VALID, f"{makefiles[0]} at {short(commit)}"
        rule = re.compile(r"^" + re.escape(target) + r"\s*:(?!=)", re.MULTILINE)
        for path in makefiles:
            if rule.search(repo.read_file(commit, path) or ""):
                return VALID, f"target '{target}' defined in {path} at {short(commit)}"
        return INVALID, f"target '{target}' not defined in any Makefile at {short(commit)}"
    if first in ("python", "python3", "py") and len(rest) > 1 and rest[0] == "setup.py":
        return ((VALID, f"setup.py at {short(commit)}") if repo.path_status(commit, "setup.py") == "file"
                else (INVALID, f"no setup.py at {short(commit)}"))
    if first in ("python", "python3", "py") and rest[:2] == ["-m", "pip"]:
        first, rest = "pip", rest[2:]
    if first in ("pip", "pip3", "uv", "poetry", "pdm", "pipx", "hatch"):
        if first == "uv" and rest[:1] == ["pip"]:
            rest = rest[1:]
        verb = next((n for n, w in enumerate(rest) if w in ("install", "add", "sync")), None)
        if verb is None:
            return NOT_CHECKABLE, "no install verb"
        after = rest[verb + 1:]
        for flag in ("-r", "--requirement", "-c", "--constraint"):
            if flag in after and after.index(flag) + 1 < len(after):
                path = after[after.index(flag) + 1]
                return ((VALID, f"{path} at {short(commit)}") if repo.path_status(commit, path) == "file"
                        else (INVALID, f"{path} does not exist at {short(commit)}"))
        names = [w for w in after if not w.startswith("-")]
        if not names or names in (["."], ["-e", "."]) or "." in names:
            for root in ("pyproject.toml", "setup.py", "setup.cfg"):
                if repo.path_status(commit, root) == "file":
                    return VALID, f"{root} at {short(commit)}"
            return INVALID, f"no pyproject.toml, setup.py or setup.cfg in the root at {short(commit)}"
        packages = facts(repo, commit).packages
        for name in names:
            bare = re.split(r"[=<>~!\[;@]", name.lower().strip("'\""))[0].replace("-", "_")
            if bare not in packages and bare.replace("_", "-") not in packages:
                return INVALID, f"package '{bare}' is not declared in the project's manifests at {short(commit)}"
        return VALID, f"package declared in the project's manifests at {short(commit)}"
    return NOT_CHECKABLE, f"'{first}' is not a supported install or build tool"


# ---------- kind 2: command-line usage ------------------------------------------------------
PARSER_IMPORT = (r"^[[:space:]]*(import|from)[[:space:]]+(argparse|click|typer)([^A-Za-z0-9_]|$)|"
                 r"(require\(|from[[:space:]]+|import[[:space:]]+)['\"](commander|yargs)(/[A-Za-z0-9_/]*)?['\"]")
DEFINERS = {"add_argument", "add_option", "option", "Option", "requiredOption", "addOption", "options",
            "version", "version_option", "helpOption"}


def _string(node):
    """Content of a string literal node (Python or JavaScript), or None."""
    if node.type not in ("string", "template_string"):
        return None
    return "".join(c.text.decode("utf-8", "replace") for c in node.children
                   if c.type in ("string_content", "string_fragment"))


@lru_cache(maxsize=1024)
def parser_files(repo, commit):
    """Code files at the commit that import a supported argument parser."""
    out = _git(repo, "grep", "-l", "-I", "-E", "-e", PARSER_IMPORT, commit, "--",
               "*.py", "*.js", "*.mjs", "*.cjs", "*.jsx", "*.ts", "*.tsx", *NOT_EVIDENCE)
    return tuple(line.split(":", 1)[1] for line in out.splitlines())


@lru_cache(maxsize=1024)
def defined_options(repo, commit, path):
    """Option names (with dashes) defined by the argument-parser calls of one file."""
    raw = (repo.read_file(commit, path) or "").encode("utf-8")
    language = CODE_LANGUAGES.get("." + path.rsplit(".", 1)[-1].lower())
    if not language:
        return frozenset()
    typer_file = language == "python" and re.search(rb"^\s*(import|from)\s+typer\b", raw, re.M)
    names, stack = set(), [PARSERS[language].parse(raw).root_node]

    def add(value, bare=False):
        if bare and re.fullmatch(r"[A-Za-z][\w-]*", value):        # yargs: 'out-dir' defines --out-dir
            names.add(("--" if len(value) > 1 else "-") + value)
            return
        for token in re.split(r"[\s,|/=<>\[\]]+", value):
            if re.fullmatch(r"--?[A-Za-z0-9][\w-]*", token):
                names.add(token)

    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type in ("call", "call_expression"):
            function = node.child_by_field_name("function")
            arguments = node.child_by_field_name("arguments")
            name = function.text.decode("utf-8", "replace").rsplit(".", 1)[-1] if function else ""
            if name not in DEFINERS or arguments is None:
                continue
            if name in ("version", "version_option"):                 # commander, click
                names.update({"--version", "-V"} if language != "python" else {"--version"})
                flags = arguments.named_children[1:2] if language != "python" else []
                for argument in flags:
                    if _string(argument) is not None:
                        add(_string(argument))
                continue
            positional = [a for a in arguments.named_children if a.type not in ("keyword_argument", "comment")]
            if language != "python":
                positional = positional[:1]                  # commander/yargs: flags first, then the description
            settings = arguments.named_children[1:2] if language != "python" else []
            for argument in settings:                         # yargs .option('out', {alias: 'o'})
                if argument.type == "object":
                    add_aliases(argument, add)
            for argument in positional:
                value = _string(argument)
                if value is not None:
                    add(value, bare=language != "python")
                elif argument.type == "object":                           # yargs .options({...})
                    for pair in argument.named_children:
                        if pair.type != "pair":
                            continue
                        key = pair.child_by_field_name("key")
                        add(_string(key) if _string(key) is not None else key.text.decode(), bare=True)
                        value_node = pair.child_by_field_name("value")
                        if value_node is not None and value_node.type == "object":
                            add_aliases(value_node, add)
        elif typer_file and node.type == "parameters":
            for parameter in node.named_children:
                ident = parameter if parameter.type == "identifier" else next(
                    (c for c in parameter.named_children if c.type == "identifier"), None)
                if ident is not None and ident.text not in (b"self", b"cls", b"ctx"):
                    names.add("--" + ident.text.decode().replace("_", "-"))
    return frozenset(names)


def add_aliases(obj, add):
    """yargs option settings: the alias key also defines option names."""
    for pair in obj.named_children:
        key = pair.child_by_field_name("key") if pair.type == "pair" else None
        if key is not None and key.text.strip(b"'\"") == b"alias":
            value = pair.child_by_field_name("value")
            strings = [value] if value.type == "string" else value.named_children
            for item in strings:
                if _string(item) is not None:
                    add(_string(item), bare=True)


def option_defined(repo, commit, option):
    """Code file whose argument parser defines the option, or None."""
    files = parser_files(repo, commit)
    hint = _HINT["path"]
    ordered = ([hint] if hint in files else []) + [f for f in files if f != hint]
    for path in ordered:
        if option in ("--help", "-h") or option in defined_options(repo, commit, path):
            return path
    return None


def option_in_code(repo, commit, option):
    """Code file in which the option occurs outside comments (as written, or as the
    parameter name out_dir for --out-dir), or None."""
    pattern = re.compile(r"(?<![\w-])" + re.escape(option) + r"(?![\w-])")
    path = occurs(repo, commit, option, pattern=pattern, code_only=True)
    if path:
        return path
    parameter = option.lstrip("-").replace("-", "_")
    if len(parameter) > 2:
        return occurs(repo, commit, parameter, code_only=True)
    return None


def option_found(repo, commit, option):
    """File defining the option in an argument parser (evidence of kind 2), or None."""
    return option_defined(repo, commit, option)


GENERATED = re.compile(r"^(\./)?(node_modules|dist|build|out|target|bin/Release|bin/Debug|release|"
                       r"\.venv|venv)/|\.(AppImage|exe|dmg|msi|deb|rpm|apk)$|-(darwin|linux|windows)-",
                       re.IGNORECASE)


def check_cli(repo, commit, text):
    words = text.split()
    if words and (GENERATED.search(words[0]) or (len(words) > 1 and GENERATED.search(words[1])
                                                 and words[0].lower() in ("python", "python3", "node"))):
        return NOT_CHECKABLE, "runs a build output or downloaded binary, not a repository file"
    options = [w.split("=")[0] for w in words if w.startswith("--") and len(w) > 2]
    if words and not words[0].startswith("-"):
        first = words[0].lower()
        if first in ("python", "python3", "py", "node", "deno", "bun", "ts-node") and len(words) > 1:
            if words[1] == "-m":
                command_ok = True
            else:
                script = words[1].lstrip("./") if words[1].startswith("./") else words[1]
                status = repo.path_status(commit, script)
                if status == "in submodule":
                    return NOT_CHECKABLE, f"{script} is inside a submodule"
                if status != "file":
                    return INVALID, f"script {script} does not exist at {short(commit)}"
                command_ok = True
        elif first.startswith(("./", "bin/", "scripts/")):
            script = first[2:] if first.startswith("./") else first
            if repo.path_status(commit, words[0][2:] if words[0].startswith("./") else words[0]) != "file":
                return INVALID, f"script {words[0]} does not exist at {short(commit)}"
            command_ok = True
        else:
            name = words[1].lower() if first in ("npx", "pnpx", "bunx", "uvx", "pipx") and len(words) > 1 else first
            project = facts(repo, commit)
            command_ok = name in project.commands or name in project.packages
            if not command_ok:
                return INVALID, f"command '{name}' is not declared in the project's manifests at {short(commit)}"
    elsewhere = None
    for option in options:
        if option_defined(repo, commit, option):
            continue
        path = option_in_code(repo, commit, option)
        if path is None:
            return INVALID, f"option '{option}' does not occur in the source code at {short(commit)}"
        elsewhere = elsewhere or (option, path)
    if elsewhere:
        return NOT_CHECKABLE, (f"option '{elsewhere[0]}' occurs in {elsewhere[1]} but is not defined by a "
                               f"supported argument parser at {short(commit)}")
    if not options and words and words[0].startswith("-"):
        return NOT_CHECKABLE, "short option without context"
    return VALID, (f"options defined by the argument parser at {short(commit)}" if options
                   else f"command declared at {short(commit)}")


# ---------- kind 3: code names --------------------------------------------------------------
IMPORT_NAMES = [
    re.compile(r"^\s*from\s+[\w.]+\s+import\s+\(?([\w\s,]+?)\)?\s*$"),
    re.compile(r"^\s*import\s+(?:type\s+)?\{([^}]*)\}"),
    re.compile(r"^\s*import\s+(?:type\s+)?(\w+)\s*(?:,|\s+from)"),
    re.compile(r"^\s*(?:const|let|var)\s+\{([^}]*)\}\s*=\s*require"),
    re.compile(r"^\s*(?:const|let|var)\s+(\w+)\s*=\s*require"),
]


DEFINITIONS = {"function_definition", "class_definition",                        # Python
               "function_declaration", "generator_function_declaration", "class_declaration",
               "abstract_class_declaration", "method_definition", "public_field_definition",
               "field_definition", "interface_declaration", "type_alias_declaration",
               "enum_declaration", "function_signature", "method_signature",
               "property_signature", "abstract_method_signature"}             # JavaScript, TypeScript
NAME_NODES = {"identifier", "type_identifier", "property_identifier",
              "shorthand_property_identifier_pattern", "private_property_identifier"}


def _names_in(node):
    """Identifiers bound by a name or a destructuring pattern."""
    if node.type in NAME_NODES:
        return {node.text.decode("utf-8", "replace").lstrip("#")}
    if node.type in ("attribute", "member_expression"):
        last = node.child_by_field_name("attribute") or node.child_by_field_name("property")
        return _names_in(last) if last is not None else set()
    if node.type in ("object_pattern", "array_pattern", "pattern_list", "tuple_pattern",
                     "list_pattern", "pair_pattern", "object_assignment_pattern",
                     "assignment_pattern", "rest_pattern"):
        out = set()
        for child in node.named_children:
            if node.type == "pair_pattern" and child == node.child_by_field_name("key"):
                continue
            out |= _names_in(child)
        return out
    return set()


@lru_cache(maxsize=4096)
def defined_names(repo, commit, path):
    """Names defined in one Python, JavaScript or TypeScript file (tree-sitter)."""
    language = CODE_LANGUAGES.get("." + path.rsplit(".", 1)[-1].lower())
    if not language:
        return frozenset()
    raw = (repo.read_file(commit, path) or "").encode("utf-8")
    names, stack = set(), [PARSERS[language].parse(raw).root_node]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        kind = node.type
        if kind in DEFINITIONS:
            name = node.child_by_field_name("name")
            if name is not None:
                names |= _names_in(name)
        elif kind == "enum_body":
            names |= {c.text.decode() for c in node.named_children if c.type == "property_identifier"}
        elif kind == "enum_assignment":
            name = node.child_by_field_name("name")
            if name is not None:
                names |= _names_in(name)
        elif kind == "variable_declarator":
            name = node.child_by_field_name("name")
            if name is not None:
                names |= _names_in(name)
        elif kind in ("assignment", "assignment_expression"):
            left = node.child_by_field_name("left")
            if left is not None:
                names |= _names_in(left)
        elif kind == "pair":
            key = node.child_by_field_name("key")
            if key is not None:
                names |= _names_in(key) or ({_string(key)} if _string(key) else set())
        elif kind == "export_specifier":
            for field in ("name", "alias"):
                n = node.child_by_field_name(field)
                if n is not None:
                    names |= _names_in(n)
    return frozenset(names)


DEFINITION_GLOBS = ["*.py", "*.js", "*.mjs", "*.cjs", "*.jsx", "*.ts", "*.tsx"]


def module_file(repo, commit, name):
    """Path of a module or package of this (dotted) name in the tree, or None."""
    stem = name.replace(".", "/")
    endings = [f"{stem}.py", f"{stem}/__init__.py"] + \
              [f"{stem}{e}" for e in (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte")] + \
              [f"{stem}/index{e}" for e in (".js", ".mjs", ".ts", ".tsx", ".jsx")]
    for path, (_, kind) in repo.tree(commit).items():
        if kind == "blob" and "node_modules/" not in path and \
                any(path == e or path.endswith("/" + e) for e in endings):
            return path
    return None


def definition_file(repo, commit, name):
    """File defining the name (its last part, if dotted) or the module of that name."""
    last = name.rsplit(".", 1)[-1]
    if not re.fullmatch(r"[A-Za-z_$][\w$]*", last):
        return None
    hint = _HINT["path"]
    if hint and hint.endswith(tuple(g[1:] for g in DEFINITION_GLOBS)) and \
            repo.path_status(commit, hint) == "file" and last in defined_names(repo, commit, hint):
        return hint
    out = _git(repo, "grep", "-l", "-I", "-w", "-F", "-e", last, commit, "--", *DEFINITION_GLOBS, *NOT_EVIDENCE)
    for line in out.splitlines():
        path = line.split(":", 1)[1]
        if path != hint and last in defined_names(repo, commit, path):
            return path
    if re.fullmatch(r"[A-Za-z_][\w.]*", name):
        return module_file(repo, commit, name)
    return None


def imported_names(text):
    for pattern in IMPORT_NAMES:
        m = pattern.match(text)
        if m:
            return [n for n in (x.strip().split(" as ")[0].strip() for x in m.group(1).split(","))
                    if re.fullmatch(r"[A-Za-z_$][\w$]*", n)]
    return []


def _code_name_status(repo, commit, name):
    path = definition_file(repo, commit, name)
    if path:
        return VALID, f"'{name}' defined in {path} at {short(commit)}"
    used = occurs(repo, commit, name, code_only=True)
    if used:
        return NOT_CHECKABLE, (f"'{name}' occurs in {used} but is not defined in the project's Python, "
                               f"JavaScript or TypeScript code at {short(commit)}")
    return INVALID, f"'{name}' not found in the source code at {short(commit)}"


def check_code_name(repo, commit, text, piece_kind):
    if piece_kind == "import":
        names = imported_names(text)
        if not names:
            module = re.search(r"import\s+([\w.]+)|from\s+['\"]([^'\"]+)['\"]", text)
            return NOT_CHECKABLE, "no imported names" if not module else "module import only"
        results = [(name, _code_name_status(repo, commit, name)) for name in names]
        for name, (status, message) in results:
            if status == INVALID:
                return status, message
        for name, (status, message) in results:
            if status == NOT_CHECKABLE:
                return status, message
        return VALID, f"imported names defined in the project at {short(commit)}"
    name = re.sub(r"\(.*\)$", "", text).strip()
    if not name:
        return NOT_CHECKABLE, "empty name"
    return _code_name_status(repo, commit, name)


# ---------- kind 4: file and folder paths ---------------------------------------------------
def check_path(repo, commit, text):
    path = text.strip().strip("'\"`")
    if path.startswith("cd "):
        path = path[3:].strip()
        if path.lower().rstrip("/") == repo.name.split("/")[1].lower():
            return VALID, "the repository's own folder (after cloning)"
    path = re.sub(r"^\./", "", path).rstrip("/")
    if not path or any(c in path for c in "*?$[]{}"):
        return NOT_CHECKABLE, "pattern or variable in the path"
    status = repo.path_status(commit, path)
    if status in ("file", "folder"):
        return VALID, f"{path} exists ({status}) at {short(commit)}"
    if status == "in submodule":
        return NOT_CHECKABLE, f"{path} is inside a submodule"
    ending = "/" + path
    for candidate in repo.tree(commit):
        if candidate.endswith(ending):
            return VALID, f"{candidate} exists at {short(commit)}"
    if "/" in path and not text.strip().strip("'\"`").endswith("/") and "." not in path.rsplit("/", 1)[1]:
        # owner/name form: the repository's own name, or a name the code uses as a string
        if path.lower() == repo.name.lower():
            return NOT_CHECKABLE, f"{path} is the repository's own name, not a path"
        found = occurs(repo, commit, path, pattern=re.compile(r"([\"'`])" + re.escape(path) + r"\1"))
        if found:
            return NOT_CHECKABLE, f"{path} does not exist as a path but occurs in {found} as a string"
    return INVALID, f"{path} does not exist at {short(commit)}"


# ---------- kind 5: version requirements ----------------------------------------------------
def _version(spec):
    m = re.search(r"(\d+(?:\.\d+)*)", spec or "")
    return m.group(1) if m else None


def declared_version(repo, commit, tool):
    if tool == "python":
        text = repo.read_file(commit, "pyproject.toml")
        if text:
            try:
                data = tomllib.loads(text)
                spec = data.get("project", {}).get("requires-python") or \
                    data.get("tool", {}).get("poetry", {}).get("dependencies", {}).get("python")
                if isinstance(spec, str) and _version(spec):
                    return _version(spec), "pyproject.toml"
            except tomllib.TOMLDecodeError:
                pass
        for path in ("setup.py", "setup.cfg"):
            m = re.search(r"python_requires\s*[=:]\s*['\"]?([^'\"\n,]+)", repo.read_file(commit, path) or "")
            if m and _version(m.group(1)):
                return _version(m.group(1)), path
    if tool in ("node", "nodejs", "node.js", "npm"):
        try:
            engines = json.loads(repo.read_file(commit, "package.json") or "{}").get("engines", {})
        except ValueError:
            engines = {}
        spec = engines.get("npm" if tool == "npm" else "node") if isinstance(engines, dict) else None
        if isinstance(spec, str) and _version(spec):
            return _version(spec), "package.json"
    return None, None


VERSION_FILES = {"python": [(".python-version", r"^\s*(?:python-)?(\d+(?:\.\d+)*)"),
                            ("runtime.txt", r"^\s*python-(\d+(?:\.\d+)*)"),
                            ("Pipfile", r"python_version\s*=\s*['\"](\d+(?:\.\d+)*)")],
                 "node": [(".nvmrc", r"^\s*v?(\d+(?:\.\d+)*)"), (".node-version", r"^\s*v?(\d+(?:\.\d+)*)")]}


def pinned_version(repo, commit, tool):
    """(version, file) pinned in a version file of the tool, or (None, None)."""
    tool = "node" if tool in ("node", "nodejs", "node.js") else tool
    for path, pattern in VERSION_FILES.get(tool, []):
        m = re.search(pattern, repo.read_file(commit, path) or "", re.M)
        if m:
            return m.group(1), path
    return None, None


def check_version(repo, commit, text):
    m = re.search(r"\b(python|node(?:\.js)?|nodejs|npm)\b\D{0,30}?v?(\d+(?:\.\d+)*)", text, re.IGNORECASE)
    if not m:
        return NOT_CHECKABLE, "tool or version not recognised"
    tool, stated = m.group(1).lower(), m.group(2)
    declared, path = declared_version(repo, commit, "python" if tool == "python" else tool)
    if not declared:
        pinned, path = pinned_version(repo, commit, tool)
        if not pinned:
            return NOT_CHECKABLE, f"no {tool} version declared at {short(commit)}"
        def number(v):
            return [int(x) for x in v.split(".")[:len(stated.split("."))]]
        if number(pinned) + [0] * (len(stated.split(".")) - len(number(pinned))) >= number(stated):
            return VALID, f"{path} pins {pinned}, at least {stated}, at {short(commit)}"
        return INVALID, f"README states {stated}, {path} pins {pinned} at {short(commit)}"
    parts = len(stated.split("."))
    if declared.split(".")[:parts] + ["0"] * (parts - len(declared.split("."))) == stated.split("."):
        return VALID, f"{path} declares {declared} at {short(commit)}"
    return INVALID, f"README states {stated}, {path} declares {declared} at {short(commit)}"


# ---------- kind 6: environment variables ---------------------------------------------------
def check_variable(repo, commit, text):
    m = re.match(r"^(?:export\s+|set\s+|\$env:)?([A-Za-z_][A-Za-z0-9_]*)=", text)
    name = m.group(1) if m else text.strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return NOT_CHECKABLE, "not a variable name"
    if name.upper() in SYSTEM_VARIABLES:
        return NOT_CHECKABLE, f"{name} is a system variable"
    path = variable_read(repo, commit, name)
    if path:
        return VALID, f"{name} read or listed in {path} at {short(commit)}"
    path = occurs(repo, commit, name)
    if path:
        return NOT_CHECKABLE, (f"{name} occurs in {path} but is not read through the environment "
                               f"or listed in an example environment file at {short(commit)}")
    return INVALID, f"{name} does not occur in code or configuration at {short(commit)}"


ENV_READ = re.compile(r"environ|getenv|Getenv|GetEnv|LookupEnv|process\.env|import\.meta\.env|Deno\.env|"
                      r"sys\.env|env::var|env!|System\.getenv|ENV\[|ENV\.fetch")
SHELL = (".sh", ".bash", ".zsh")


def env_example(path):
    base = path.rsplit("/", 1)[-1].lower()
    return bool(re.search(r"(^\.?env\b|\.env$)", base) and re.search(r"example|sample|template|dist", base))


def _reads(repo, commit, path, name):
    """True if the file reads the variable (code) or lists it (example environment file)."""
    if env_example(path):
        return bool(re.search(r"^\s*#?\s*(export\s+)?" + re.escape(name) + r"\s*=",
                              repo.read_file(commit, path) or "", re.M))
    word = re.compile(r"(?<![\w$])" + re.escape(name) + r"(?![\w])")
    text = _without_comments(repo, commit, path)
    shell = path.lower().endswith(SHELL)
    for line in text.splitlines():
        if word.search(line) and (ENV_READ.search(line) or
                                  (shell and re.search(r"\$\{?" + re.escape(name) + r"\b", line))):
            return True
    return False


def variable_read(repo, commit, name):
    """First file that reads or lists the variable, or None (hint first)."""
    hint = _HINT["path"]
    if hint and repo.path_status(commit, hint) == "file" and name in (repo.read_file(commit, hint) or "") \
            and _reads(repo, commit, hint, name):
        return hint
    out = _git(repo, "grep", "-l", "-I", "-F", "-e", name, commit, "--", ".", *NOT_EVIDENCE)
    for line in out.splitlines():
        path = line.split(":", 1)[1]
        if path != hint and _reads(repo, commit, path, name):
            return path
    return None


# ---------- kind 7: internal links ----------------------------------------------------------
def heading_slugs(markdown):
    """GitHub anchors of the headings and explicit anchors in a Markdown text."""
    slugs, counts, in_fence = set(), {}, False
    lines = markdown.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^\s{0,3}(```|~~~)", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$", line)
        title = m.group(1) if m else None
        if not title and i + 1 < len(lines) and re.match(r"^\s{0,3}(=+|-+)\s*$", lines[i + 1]) and line.strip():
            title = line.strip()
        for anchor in re.findall(r"""<a\s+(?:name|id)=["']([^"']+)["']""", line):
            slugs.add(anchor.lower())
        if title:
            title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", title)
            title = re.sub(r"<[^>]+>", "", title).replace("`", "")
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            n = counts.get(slug, 0)
            counts[slug] = n + 1
            slugs.add(slug if n == 0 else f"{slug}-{n}")
    return slugs


def resolve_link(repo, target, readme_path):
    """(path in the repository, anchor) of an internal link, or None if the link
    points to a GitHub page of the repository that is not a file."""
    own = f"https://github.com/{repo.name}".lower()
    if target.lower().startswith(own):
        parts = urlsplit(target)
        rest = parts.path.split("/")[3:]
        if len(rest) >= 3 and rest[0] in ("blob", "tree", "raw"):
            target = "/".join(rest[2:]) + ("#" + parts.fragment if parts.fragment else "")
        else:
            return None
    target = target.split("?")[0]
    path, _, anchor = target.partition("#")
    path = re.sub(r"^\./", "", unquote(path).lstrip("/")).rstrip("/")
    base = readme_path.rsplit("/", 1)[0] + "/" if "/" in readme_path else ""
    return (base + path if path else readme_path), unquote(anchor)


def check_link(repo, commit, target, readme_path):
    resolved = resolve_link(repo, target, readme_path)
    if resolved is None:
        return NOT_CHECKABLE, "link to a GitHub page of the repository (not a file)"
    path, anchor = resolved
    status = repo.path_status(commit, path)
    if status == "in submodule":
        return NOT_CHECKABLE, f"{path} is inside a submodule"
    if status == "missing":
        return INVALID, f"link target {path} does not exist at {short(commit)}"
    if anchor and status == "file" and path.lower().endswith((".md", ".markdown", ".mdown", ".mkdn", ".mkd")):
        if anchor.lower() not in heading_slugs(repo.read_file(commit, path) or ""):
            return INVALID, f"heading #{anchor} not found in {path} at {short(commit)}"
        return VALID, f"heading #{anchor} found in {path} at {short(commit)}"
    return VALID, f"{path} exists at {short(commit)}"


# ---------- dispatcher ----------------------------------------------------------------------
def check_instruction(repo, commit, claim):
    """(status, evidence message) of one claim (a dict with claim_type, text, scope,
    piece_kind and readme_path) at one commit."""
    if claim["scope"] == "external":
        return NOT_CHECKABLE, "external instruction"
    _HINT["path"] = claim.get("evidence_file")
    kind, text = claim["claim_type"], claim["text"]
    if kind == 1:
        return check_install(repo, commit, text)
    if kind == 2:
        return check_cli(repo, commit, text)
    if kind == 3:
        return check_code_name(repo, commit, text, claim.get("piece_kind", ""))
    if kind == 4:
        return check_path(repo, commit, text)
    if kind == 5:
        return check_version(repo, commit, text)
    if kind == 6:
        return check_variable(repo, commit, text)
    if kind == 7:
        return check_link(repo, commit, text, claim.get("readme_path") or "README.md")
    return NOT_CHECKABLE, "unknown kind"
