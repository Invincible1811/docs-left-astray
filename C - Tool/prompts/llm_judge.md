# LLM-judge prompt (experiment D4)

Model: Qwen2.5-Coder-7B-Instruct, run locally with Ollama; temperature 0; fixed seed.
Input: one drift event kept by the rule-based triage (detector D1).
Adapted from the alert-judge criteria of Baek, Krampf and Pradel (2026): a warning is
accepted only if it reports a README problem introduced by the commit and supported by
the evidence. The prompt is tested on the development warnings and locked with the
detector; it is not changed after the study repositories are analysed.

## System message
You review warnings from a tool that checks README files against the code of their own
repository. Each warning says that an instruction in the README was correct before a
commit and became incorrect because of that commit. Decide whether the warning reports a
real documentation problem. Use only the information given. Answer in JSON only.

## User message
Repository: {repository}
README section: {section}
README instruction (unchanged by the commit): {instruction}
Kind of instruction: {kind_name}
Check before the commit: valid ({message_before})
Check after the commit: invalid ({message_after})
Commit message (first line): {commit_subject}
Change to the evidence file {evidence_file} in this commit:
{evidence_diff}
README text around the instruction:
{readme_excerpt}

Confirm the warning if a reader who follows the README instruction after this commit
would be misled, because the commit removed, renamed or changed what the instruction
refers to.

Reject the warning if any of the following holds:
1. the instruction refers to something outside this repository, such as a file the
   tool creates in the user's own project, a third-party package, or a platform name;
2. the change does not affect what the instruction says (for example, the element was
   moved within the repository and the instruction is still correct);
3. the warning is speculative or not supported by the change shown;
4. the instruction is an example, a placeholder or intentionally incomplete;
5. the README line only describes the past, such as a former name or location, and does
   not tell the reader to use it.

Answer with exactly this JSON:
{"decision": "confirm" or "reject", "reason_number": 0 if confirmed, otherwise 1 to 5,
 "explanation": "one sentence"}
