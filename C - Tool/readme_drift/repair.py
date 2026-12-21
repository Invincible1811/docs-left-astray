"""LLM repair of one confirmed drift event: prompts R1 (with the code change) and R2 (without).

Everything shown to the model comes from the breaking commit and its parent. The answer is
a list of line edits inside the README section, applied here by rule; an edit outside the
section, or edits that overlap, make the repair unusable.
"""
import json
import re
import time

from . import checks, judge

PROMPT = "llm_repair.md"
MAX_SECTION = 80                 # README lines shown; longer sections are cut around the instruction
MAX_FILES = 60                   # changed files listed
ACTIONS = ("replace", "remove", "not enough information")

ANSWER = {"type": "object", "required": ["summary", "action", "edits"], "properties": {
    "summary": {"type": "string"}, "action": {"type": "string", "enum": list(ACTIONS)},
    "edits": {"type": "array", "items": {
        "type": "object", "required": ["first_line", "last_line", "new_text"],
        "properties": {"first_line": {"type": "integer"}, "last_line": {"type": "integer"},
                       "new_text": {"type": "string"}}}}}}


def section_bounds(lines, line):
    """(first, last) line numbers of the README section holding a line: from its heading to
    the line before the next heading, cut to MAX_SECTION lines around the instruction."""
    headings, fence = [], None
    for n, text in enumerate(lines, 1):
        mark = re.match(r"\s{0,3}(`{3,}|~{3,})", text)
        if mark and (fence is None or (mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence))):
            fence = mark.group(1) if fence is None else None
        elif fence is None and re.match(r"\s{0,3}#{1,6}\s", text):
            headings.append(n)
    first = max((n for n in headings if n <= line), default=1)
    last = min((n for n in headings if n > line), default=len(lines) + 1) - 1
    if last - first + 1 > MAX_SECTION:
        first = max(first, line - MAX_SECTION // 2)
        last = min(last, first + MAX_SECTION - 1)
    return first, last


def messages(db, repo, event_id, with_change):
    """(system message, user message, README lines, section bounds). with_change: R1 or R2."""
    commit, presence = db.execute("SELECT breaking_commit, presence FROM drift_event JOIN claim USING (claim_id) "
                                  "WHERE event_id = ?", (event_id,)).fetchone()
    at = db.execute("SELECT position FROM commit_info WHERE repo_id = ? AND sha = ?",
                    (repo.repo_id, commit)).fetchone()[0]
    line, path = next((line, path) for start, end, line, path in json.loads(presence) if start <= at <= end)
    lines = repo.read_file(commit, path).splitlines()
    first, last = section_bounds(lines, line)
    files = checks._git(repo, "diff", "-M", "--name-status", f"{commit}^1", commit).splitlines()
    if len(files) > MAX_FILES:
        files = files[:MAX_FILES] + [f"[{len(files) - MAX_FILES} more files not shown]"]
    values = judge.evidence(db, repo, event_id) | {
        "readme_path": path, "readme_line": str(line), "changed_files": "\n".join(files),
        "readme_section": "\n".join(f"{n}: {lines[n - 1]}" for n in range(first, last + 1))}
    system, user = judge.prompt_parts(PROMPT)
    user = re.sub(r"^\[(?:end of )?R1 only\]\n", "", user, flags=re.M) if with_change else \
        re.sub(r"^\[R1 only\]\n.*?^\[end of R1 only\]\n", "", user, flags=re.M | re.S)
    return system, judge.fill(user, values), lines, (first, last)


def parse(content):
    """The answer as a dict, or None if it is not valid JSON with the expected fields."""
    try:
        answer = json.loads(content)
        edits = [(int(e["first_line"]), int(e["last_line"]), str(e["new_text"])) for e in answer["edits"]]
        if answer["action"] not in ACTIONS or bool(edits) == (answer["action"] == ACTIONS[2]):
            return None
        return {"summary": str(answer["summary"]), "action": answer["action"], "edits": edits}
    except (TypeError, KeyError, ValueError):
        return None


def apply(lines, bounds, edits):
    """README lines after the edits, or None if an edit is outside the section or overlaps another."""
    out, used = list(lines), bounds[1] + 1
    for first, last, new in sorted(edits, reverse=True):
        if not bounds[0] <= first <= last < used:
            return None
        out[first - 1:last] = new.split("\n") if new else []
        used = first
    return out


def ask(system, user, model="flash"):
    """Repair proposed by the model as a dict, with its token counts and time in seconds."""
    conversation = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    for _ in range(3):                               # an unusable answer is asked for again
        start = time.monotonic()
        if model == "qwen":
            reply = judge._post(judge.OLLAMA, {"model": judge.MODELS[model], "stream": False, "format": ANSWER,
                                               "messages": conversation,
                                               "options": judge.OPTIONS | {"num_predict": 2000}})
            content, usage = reply["message"]["content"], (reply.get("prompt_eval_count"), reply.get("eval_count"))
        else:
            reply = judge._post(judge.DEEPSEEK, {"model": judge.MODELS[model], "messages": conversation,
                                                 "max_tokens": 16000, "thinking": {"type": "enabled"},
                                                 "reasoning_effort": judge.EFFORT,
                                                 "response_format": {"type": "json_object"}},
                                {"Authorization": f"Bearer {judge._deepseek_key()}"})
            content = reply["choices"][0]["message"]["content"]
            usage = (reply["usage"]["prompt_tokens"], reply["usage"]["completion_tokens"])
        answer = parse(content)
        if answer:
            return answer | {"prompt_tokens": usage[0], "answer_tokens": usage[1],
                             "seconds": round(time.monotonic() - start, 1)}
    return {"summary": "", "action": "no usable answer", "edits": [], "prompt_tokens": usage[0],
            "answer_tokens": usage[1], "seconds": round(time.monotonic() - start, 1)}
