"""Split a README version into pieces: code blocks, shell commands, inline code and links.

The Markdown is parsed with markdown-it-py (CommonMark, with tables enabled);
shell code blocks are split into single commands with bashlex.

Piece fields
    kind          code block | command | inline code | link
    text          the exact content (for links: the link text)
    line_start, line_end   1-based lines in the README version
    section       heading path, e.g. "Installation > From source"
    language      info string of the code block (e.g. bash, python); empty if none
    parent        number of the code block a command was taken from
    sentence      for inline code and links: the sentence containing them
    target        for links: the link target (URL or relative path)
    is_image      for links: 1 if the link is an image or a badge, else 0
    fingerprint   identifies the same piece across README versions, independent
                  of its line number: hash of kind, normalised text (for links,
                  text and target) and the occurrence number among identical pieces

Rules for shell blocks
    - A block is a shell block if its language is one of SHELL_LANGUAGES, or if
      it has no language and its first non-empty line starts with a prompt or
      with a common command (COMMON_COMMANDS).
    - If any line starts with a prompt ($, %, >, PS>), only prompt lines are
      commands and the other lines are treated as output; otherwise every line
      is a command. Comment lines (#) and empty lines are dropped.
    - Lines ending in a backslash are joined with the next line.
    - Each logical line is split with bashlex at ;, && and || ; a pipeline
      (a | b) stays one command. If bashlex cannot parse a line, the whole line
      is kept as one command.
Inline code inside the text of a link to another site is not a piece of its own:
the link is the instruction.
Not parsed: HTML blocks, plain-text URLs that are not Markdown links, and text
inside tables other than inline code and links.
"""
import hashlib
import re
from dataclasses import dataclass

import bashlex
from markdown_it import MarkdownIt

SHELL_LANGUAGES = {"bash", "sh", "shell", "zsh", "console", "shell-session",
                   "sh-session", "shellsession", "terminal", "cmd", "bat", "batch",
                   "powershell", "ps", "ps1", "pwsh", "fish"}
NOT_BASHLEX = {"cmd", "bat", "batch", "powershell", "ps", "ps1", "pwsh", "fish"}
COMMON_COMMANDS = {"pip", "pip3", "pipx", "python", "python3", "py", "uv", "poetry",
                   "conda", "npm", "npx", "yarn", "pnpm", "bun", "deno", "node",
                   "git", "cd", "docker", "docker-compose", "make", "curl", "wget",
                   "export", "brew", "apt", "apt-get", "sudo", "cargo", "go", "mkdir",
                   "cp", "mv", "source", "chmod"}
PROMPT = re.compile(r"^\s*(\$|%|>|PS>|PS [^>]*>)\s+")
SENTENCE_END = re.compile(r"(?<=[.!?:])\s+")

md = MarkdownIt("commonmark").enable("table").enable("strikethrough")


@dataclass
class Piece:
    kind: str
    text: str
    line_start: int
    line_end: int
    section: str
    language: str = ""
    parent: int | None = None
    sentence: str = ""
    target: str = ""
    is_image: int = 0
    fingerprint: str = ""


def _normalise(text):
    return re.sub(r"\s+", " ", text).strip()


def _is_shell_block(language, content):
    if language.lower() in SHELL_LANGUAGES:
        return True
    if language:
        return False
    first = next((line for line in content.splitlines() if line.strip()), "")
    if PROMPT.match(first):
        return True
    word = first.strip().split(" ", 1)[0]
    return word in COMMON_COMMANDS


def _logical_lines(content, first_line):
    """(text, start line, end line) for each command line of a shell block."""
    raw = content.splitlines()
    prompted = any(PROMPT.match(line) for line in raw)
    lines, i = [], 0
    while i < len(raw):
        start, text = i, raw[i]
        while text.rstrip().endswith("\\") and i + 1 < len(raw):
            i += 1
            text = text.rstrip()[:-1] + " " + raw[i].strip()
        i += 1
        if prompted:
            if not PROMPT.match(text):
                continue                      # output line
            text = PROMPT.sub("", text, count=1)
        stripped = _normalise(text)
        if not stripped or stripped.startswith("#"):
            continue
        lines.append((stripped, first_line + start, first_line + i - 1))
    return lines


def _split_commands(line, language):
    """Split one logical shell line at ;, && and || (pipelines stay whole)."""
    if language.lower() in NOT_BASHLEX:
        return [line]
    try:
        trees = bashlex.parse(line)
    except Exception:                         # unparsable shell syntax
        return [line]
    commands = []
    for tree in trees:
        parts = tree.parts if tree.kind == "list" else [tree]
        for part in parts:
            if part.kind in ("command", "pipeline", "compound"):
                commands.append(line[part.pos[0]:part.pos[1]].strip())
    return commands or [line]


def _sentence(paragraph, needle):
    for sentence in SENTENCE_END.split(paragraph):
        if needle and needle in sentence:
            return _normalise(sentence)[:300]
    return _normalise(paragraph)[:300]


def _inline_line(source_lines, start, end, needle, cursor):
    """Line (1-based) of the next occurrence of needle in source lines [start, end)."""
    for n in range(max(start, cursor), end):
        if needle in source_lines[n]:
            return n + 1, n
    return start + 1, cursor


def parse(text):
    """Pieces of one README version, in document order."""
    tokens = md.parse(text)
    source = text.splitlines()
    pieces, headings, block_no = [], [], 0
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "heading_open":
            level = int(tok.tag[1])
            title = _normalise(tokens[i + 1].content)
            headings[:] = [h for h in headings if h[0] < level] + [(level, title)]
        section = " > ".join(h[1] for h in headings)

        if tok.type in ("fence", "code_block") and tok.map:
            block_no += 1
            language = tok.info.strip().split(" ")[0] if tok.type == "fence" else ""
            first = tok.map[0] + 2 if tok.type == "fence" else tok.map[0] + 1
            last = first + max(len(tok.content.splitlines()), 1) - 1
            pieces.append(Piece("code block", tok.content.rstrip("\n"), first, last,
                                section, language, block_no))
            if _is_shell_block(language, tok.content):
                for line, start, end in _logical_lines(tok.content, first):
                    for command in _split_commands(line, language):
                        pieces.append(Piece("command", command, start, end, section,
                                            language, block_no))

        if tok.type == "inline" and tok.map and tokens[i - 1].type != "heading_open":
            paragraph = "".join(" " if c.type in ("softbreak", "hardbreak") else c.content
                                for c in tok.children or [])
            start, end, cursor = tok.map[0], tok.map[1], tok.map[0]
            children = tok.children or []
            in_external_link, inside = set(), None
            for j, child in enumerate(children):
                if child.type == "link_open":
                    inside = re.match(r"[a-z][a-z0-9+.-]*:", child.attrs.get("href", ""), re.I)
                elif child.type == "link_close":
                    inside = None
                elif inside:
                    in_external_link.add(j)
            for j, child in enumerate(children):
                if child.type == "code_inline" and j in in_external_link:
                    continue        # the text of a link to another site; the link is the instruction
                if child.type == "code_inline":
                    line, cursor = _inline_line(source, start, end, child.content, cursor)
                    pieces.append(Piece("inline code", child.content, line, line, section,
                                        sentence=_sentence(paragraph, child.content)))
                elif child.type == "link_open":
                    href = child.attrs.get("href", "")
                    inner, k = [], j + 1
                    while k < len(children) and children[k].type != "link_close":
                        inner.append(children[k])
                        k += 1
                    label = "".join(c.content for c in inner)
                    image = any(c.type == "image" for c in inner)
                    line, cursor = _inline_line(source, start, end, href, cursor)
                    pieces.append(Piece("link", _normalise(label), line, line, section,
                                        sentence=_sentence(paragraph, label),
                                        target=href, is_image=int(image)))
                elif child.type == "image" and not (j and children[j - 1].type == "link_open"):
                    src = child.attrs.get("src", "")
                    line, cursor = _inline_line(source, start, end, src, cursor)
                    pieces.append(Piece("link", _normalise(child.content), line, line,
                                        section, target=src, is_image=1))
        i += 1

    seen = {}
    for piece in pieces:
        identity = piece.text if piece.kind != "link" else f"{piece.text} -> {piece.target}"
        key = (piece.kind, _normalise(identity))
        seen[key] = seen.get(key, 0) + 1
        piece.fingerprint = hashlib.sha1(
            f"{key[0]}|{key[1]}|{seen[key]}".encode("utf-8")).hexdigest()[:16]
    return pieces
