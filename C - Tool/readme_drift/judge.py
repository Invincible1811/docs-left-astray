"""LLM judge J1: one call to a model per warning, with the evidence in the prompt.

Prompts: version 1 is prompts/llm_judge.md, version 2 is prompts/llm_judge_v2.md.
Models: "qwen" runs locally with Ollama; "flash" and "pro" are DeepSeek models called
through the DeepSeek API, with the key read from the macOS Keychain (deepseek-api-key) or
the environment variable DEEPSEEK_API_KEY. The DeepSeek models think before they answer;
in that mode temperature has no effect, so answers can differ between calls. The evidence comes from the study database
and from Git objects at the breaking commit c and its first parent: the checks before and
after c, the change to the evidence file in c, and the README text around the instruction
at c. The model receives neither the researchers' labels nor any later commit.
"""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import checks
from . import evidence as evidence_files

MODELS = {"qwen": "qwen2.5-coder:7b", "flash": "deepseek-flash", "pro": "deepseek-v4-pro"}
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 400}
EFFORT = "high"                  # reasoning effort of the DeepSeek models
PROMPTS = {1: "llm_judge.md", 2: "llm_judge_v2.md"}
PROMPT_FOLDER = Path(__file__).resolve().parent.parent / "prompts"
OLLAMA = "http://localhost:11434/api/chat"
DEEPSEEK = "https://api.deepseek.com/chat/completions"
CONTEXT_LINES = 6                # README lines shown on each side of the instruction
MAX_DIFF = 8000                  # characters of the evidence diff; longer diffs are cut and marked
KINDS = {1: "install or build command", 2: "command-line usage", 3: "code name", 4: "file or folder path",
         5: "version requirement", 6: "environment variable", 7: "internal link"}
DECISION = {"type": "string", "enum": ["confirm", "reject"]}
STATUS = {"type": "string", "enum": ["project item", "generated", "external", "example", "past"]}
TEXT = {"type": "string"}
FIELDS = {1: {"decision": DECISION, "reason_number": {"type": "integer", "minimum": 0, "maximum": 5},
              "explanation": TEXT},
          2: {"readme_meaning": TEXT, "readme_status": STATUS, "change_effect": TEXT, "decision": DECISION}}


def prompt_parts(version):
    """(system message, user message template) of a prompt version or prompt file."""
    text = (PROMPT_FOLDER / PROMPTS.get(version, version)).read_text()
    _, system, user = re.split(r"^## (?:System|User) message\n", text, flags=re.M)
    return system.strip(), user.strip()


def evidence(db, repo, event_id):
    """Values of the prompt's fields for one drift event."""
    claim_id, kind, text, section, piece_kind, readme_path, presence, commit = db.execute(
        "SELECT claim_id, claim_type, text, readme_section, piece_kind, readme_path, presence, breaking_commit "
        "FROM drift_event JOIN claim USING (claim_id) WHERE event_id = ?", (event_id,)).fetchone()
    at = db.execute("SELECT position FROM commit_info WHERE repo_id = ? AND sha = ?",
                    (repo.repo_id, commit)).fetchone()[0]
    before = db.execute(
        "SELECT evidence_message FROM check_result JOIN commit_info ON sha = commit_sha AND repo_id = ? "
        "WHERE claim_id = ? AND status = 'valid' AND position < ? ORDER BY position DESC LIMIT 1",
        (repo.repo_id, claim_id, at)).fetchone()[0]
    after = db.execute("SELECT evidence_message FROM check_result WHERE claim_id = ? AND commit_sha = ?",
                       (claim_id, commit)).fetchone()[0]
    # the evidence file as it was just before c (claim.evidence_file holds an earlier one)
    evidence_file = evidence_files.find_evidence_at(
        repo, checks._git(repo, "rev-parse", f"{commit}^1").strip(),
        {"claim_type": kind, "text": text, "piece_kind": piece_kind, "readme_path": readme_path})
    diff = checks._git(repo, "diff", f"{commit}^1", commit, "--", evidence_file) if evidence_file else ""
    if len(diff) > MAX_DIFF:
        diff = diff[:MAX_DIFF] + "\n[... rest of the change not shown]"
    excerpt = ""
    for start, end, line, path in json.loads(presence):
        if start <= at <= end:
            lines = (repo.read_file(commit, path) or "").splitlines()
            excerpt = "\n".join(lines[max(0, line - 1 - CONTEXT_LINES):line + CONTEXT_LINES])
    return {"repository": repo.name, "section": section or "(none)", "instruction": text,
            "kind_name": KINDS[kind], "message_before": before, "message_after": after,
            "commit_subject": checks._git(repo, "log", "-1", "--format=%s", commit).strip(),
            "evidence_file": evidence_file or "(none)", "evidence_diff": diff.strip() or "(no change shown)",
            "readme_excerpt": excerpt}


def fill(template, values):
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), template)


def _post(url, body, headers=None):
    """JSON reply of a POST request; waits and tries again when the service is busy."""
    for attempt in range(4):
        request = urllib.request.Request(url, json.dumps(body).encode(),
                                         {"Content-Type": "application/json"} | (headers or {}))
        try:
            with urllib.request.urlopen(request, timeout=900) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503) or attempt == 3:
                raise RuntimeError(f"{url} answered {error.code}: "
                                   f"{error.read().decode('utf-8', 'replace')[:300]}") from None
            time.sleep(5 * 2 ** attempt)


def _deepseek_key():
    key = os.environ.get("DEEPSEEK_API_KEY") or subprocess.run(
        ["security", "find-generic-password", "-s", "deepseek-api-key", "-w"],
        capture_output=True, text=True).stdout.strip()
    if not key:
        raise RuntimeError("No DeepSeek key in the Keychain (deepseek-api-key) or DEEPSEEK_API_KEY.")
    return key


def parse(content, version):
    """The answer as a dict, or None if it is not valid JSON with the expected fields and values."""
    try:
        answer = json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return None
    for name, rule in FIELDS[version].items():
        if not isinstance(answer, dict) or name not in answer or answer[name] not in rule.get("enum", [answer[name]]):
            return None
    return {name: answer[name] for name in FIELDS[version]}


def ask(system, user, model="qwen", version=1):
    """Answer of the model as a dict, with the model that served it, token counts and seconds."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    for _ in range(3):                               # an unusable answer is asked for again
        start = time.monotonic()
        if model == "qwen":
            schema = {"type": "object", "required": list(FIELDS[version]), "properties": FIELDS[version]}
            reply = _post(OLLAMA, {"model": MODELS[model], "stream": False, "options": OPTIONS,
                                   "format": schema, "messages": messages})
            content, usage = reply["message"]["content"], (reply.get("prompt_eval_count"), reply.get("eval_count"))
        else:
            reply = _post(DEEPSEEK, {"model": MODELS[model], "messages": messages, "max_tokens": 16000,
                                     "thinking": {"type": "enabled"}, "reasoning_effort": EFFORT,
                                     "response_format": {"type": "json_object"}},
                          {"Authorization": f"Bearer {_deepseek_key()}"})
            content = reply["choices"][0]["message"]["content"]
            usage = (reply["usage"]["prompt_tokens"], reply["usage"]["completion_tokens"])
        answer = parse(content, version)
        if answer:
            return answer | {"served_by": reply.get("model"), "prompt_tokens": usage[0],
                             "answer_tokens": usage[1], "seconds": round(time.monotonic() - start, 1)}
    raise RuntimeError("Three unusable answers in a row.")
