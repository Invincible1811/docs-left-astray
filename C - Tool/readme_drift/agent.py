"""LLM judge J2: an agent that collects its own evidence before it decides.

The model receives one warning and four read-only tools. Every tool reads Git objects at
one of two commits: the breaking commit c ("after") or its first parent ("before"). Later
commits, the researchers' labels and the working tree cannot be reached, and nothing can
be written or run. The model ends by calling submit_decision. When the limit of tool calls
is reached, submit_decision is the only tool left.
"""
import json
import time

from . import checks, judge

PROMPT = "llm_judge_agent.md"
MAX_CALLS = 12                   # evidence calls per warning
MAX_LINES = 200                  # lines of a file returned by one call
MAX_CHARS = 8000                 # characters returned by one call (the evidence limit of J1)
MAX_MATCHES = 40                 # search matches returned by one call
WHEN = {"type": "string", "enum": ["before", "after"],
        "description": "the repository just before the commit, or at the commit"}


def _tool(name, description, properties):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(properties),
                       "additionalProperties": False}}}


PATH = {"type": "string", "description": "path from the repository root"}
EVIDENCE_TOOLS = [
    _tool("read_file", f"Read up to {MAX_LINES} lines of a file, with line numbers, from start_line.",
          {"path": PATH, "start_line": {"type": "integer"}, "when": WHEN}),
    _tool("search_code", "Find an exact, case-sensitive text in the repository's files. Returns file, line "
          f"number and line, up to {MAX_MATCHES} matches. Use an empty path to search everywhere.",
          {"text": {"type": "string"}, "path": PATH, "when": WHEN}),
    _tool("show_commit", "Show what the commit changed: with an empty path, the full message and the list of "
          "changed files; with a file or folder path, the line changes in it.", {"path": PATH}),
    _tool("list_folder", "List the files and folders in a folder. Use an empty path for the root.",
          {"path": PATH, "when": WHEN}),
]
SUBMIT = _tool("submit_decision", "Submit the final decision. Call it once, after examining the evidence.",
               judge.FIELDS[2])


def _cut(text):
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n[... rest not shown; narrow the request]"


class Tools:
    """The read-only tools for one warning."""

    def __init__(self, repo, commit):
        self.repo = repo
        self.commits = {"after": commit, "before": checks._git(repo, "rev-parse", f"{commit}^1").strip()}

    def read_file(self, path, start_line, when):
        text = self.repo.read_file(self.commits[when], path)
        if text is None:
            return f"No file {path} {when} the commit."
        lines = text.splitlines()
        first = max(1, int(start_line))
        shown = [f"{n}: {line[:400]}" for n, line in enumerate(lines[first - 1:first - 1 + MAX_LINES], first)]
        return _cut(f"{path} ({when} the commit, {len(lines)} lines)\n" + "\n".join(shown))

    def search_code(self, text, path, when):
        if not text.strip():
            return "The text to search for is empty."
        where = [path.strip("/")] if path.strip("/") else []
        found = checks._git(self.repo, "--literal-pathspecs", "grep", "-n", "-I", "-F", "-e", text,
                            self.commits[when], "--", *where).splitlines()
        if not found:
            return f"No match for {text!r} {when} the commit."
        matches = [line.split(":", 1)[1][:300] for line in found[:MAX_MATCHES]]
        more = f"\n[{len(found) - MAX_MATCHES} more matches not shown]" if len(found) > MAX_MATCHES else ""
        return _cut(f"{len(found)} matches {when} the commit\n" + "\n".join(matches)) + more

    def show_commit(self, path):
        before, after = self.commits["before"], self.commits["after"]
        if path.strip("/"):
            change = checks._git(self.repo, "--literal-pathspecs", "diff", before, after, "--", path.strip("/"))
            return _cut(change) or f"The commit did not change {path}."
        message = checks._git(self.repo, "log", "-1", "--format=%B", after).strip()
        return _cut(f"{message}\n\nChanged files (A added, D deleted, M modified, R renamed):\n"
                    + checks._git(self.repo, "diff", "-M", "--name-status", before, after))

    def list_folder(self, path, when):
        folder = path.strip("/")
        if self.repo.path_status(self.commits[when], folder) != "folder":
            return f"No folder {path} {when} the commit."
        start = folder + "/" if folder else ""
        entries = [p[len(start):] + ("/" if kind == "tree" else "")
                   for p, (_, kind) in self.repo.tree(self.commits[when]).items()
                   if p.startswith(start) and "/" not in p[len(start):]]
        return _cut("\n".join(sorted(entries)))

    def call(self, name, arguments):
        """Result of one tool call as text; a wrong call is explained to the model."""
        if name not in ("read_file", "search_code", "show_commit", "list_folder"):
            return f"There is no tool {name}."
        try:
            return getattr(self, name)(**arguments)
        except (TypeError, ValueError, KeyError) as error:
            return f"The call is not correct: {error}"


def messages(db, repo, event_id):
    """(system message, user message, breaking commit) for one warning."""
    commit, presence = db.execute("SELECT breaking_commit, presence FROM drift_event JOIN claim USING (claim_id) "
                                  "WHERE event_id = ?", (event_id,)).fetchone()
    at = db.execute("SELECT position FROM commit_info WHERE repo_id = ? AND sha = ?",
                    (repo.repo_id, commit)).fetchone()[0]
    line, path = next((line, path) for start, end, line, path in json.loads(presence) if start <= at <= end)
    system, user = judge.prompt_parts(PROMPT)
    values = judge.evidence(db, repo, event_id) | {"readme_line": str(line), "readme_path": path}
    return judge.fill(system, {"max_calls": str(MAX_CALLS)}), judge.fill(user, values), commit


def _chat(model, conversation, tools):
    """(assistant message, prompt tokens, answer tokens) of one request."""
    if model == "qwen":
        reply = judge._post(judge.OLLAMA, {"model": judge.MODELS[model], "stream": False, "messages": conversation,
                                           "tools": tools, "options": judge.OPTIONS | {"num_ctx": 16384}})
        return reply["message"], reply.get("prompt_eval_count") or 0, reply.get("eval_count") or 0
    reply = judge._post(judge.DEEPSEEK, {"model": judge.MODELS[model], "messages": conversation, "tools": tools,
                                         "max_tokens": 16000, "thinking": {"type": "enabled"},
                                         "reasoning_effort": judge.EFFORT},
                        {"Authorization": f"Bearer {judge._deepseek_key()}"})
    return reply["choices"][0]["message"], reply["usage"]["prompt_tokens"], reply["usage"]["completion_tokens"]


def investigate(db, repo, event_id, model="flash", chat=_chat):
    """The decision on one warning, with the steps taken, token counts and seconds. The
    decision is "none" if the agent never submits a complete one."""
    start = time.monotonic()
    system, user, commit = messages(db, repo, event_id)
    tools, steps, prompt_tokens, answer_tokens = Tools(repo, commit), [], 0, 0
    conversation = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    for _ in range(MAX_CALLS + 4):                   # a few extra turns for replies without a tool call
        offered = EVIDENCE_TOOLS + [SUBMIT] if len(steps) < MAX_CALLS else [SUBMIT]
        message, used, written = chat(model, conversation, offered)
        prompt_tokens, answer_tokens = prompt_tokens + used, answer_tokens + written
        conversation.append(message)                 # with its reasoning, as the DeepSeek API requires
        for call in message.get("tool_calls") or []:
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = None
            if name == "submit_decision":
                answer = judge.parse(json.dumps(arguments), 2)
                if answer:
                    return answer | {"steps": steps, "prompt_tokens": prompt_tokens, "answer_tokens": answer_tokens,
                                     "seconds": round(time.monotonic() - start, 1)}
                result = "The decision is not complete. Give every field with one of the allowed values."
            elif not isinstance(arguments, dict):
                result = "The arguments are not valid JSON."
            elif len(steps) >= MAX_CALLS:
                result = "No tool calls are left. Call submit_decision."
            else:
                result = tools.call(name, arguments)
                steps.append({"tool": name, "arguments": arguments, "result": result})
            conversation.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": result})
        if not message.get("tool_calls"):
            conversation.append({"role": "user", "content": "Use a tool, or call submit_decision."})
    return {field: "none" for field in judge.FIELDS[2]} | {
        "steps": steps, "prompt_tokens": prompt_tokens, "answer_tokens": answer_tokens,
        "seconds": round(time.monotonic() - start, 1)}
