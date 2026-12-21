# Lock record

The rules, judges, repair and prompts below are not changed after this date. Check with `python lock.py`.

| | |
|---|---|
| Version | 1.1 |
| Locked | 2026-12-17T14:08:07-05:00 |
| Tests | All 82 tests passed. |
| Fingerprint of all files (SHA-256) | `0f20aa58d61e2b99ec9385dadbae62785c67b46b6cd8a9711fe47284c64a4f4c` |

## Use on the study repositories
- Detection (RQ1, RQ2): rules only, no LLM.
- Judge J1: prompt version 2, three models, three runs per warning, majority decision. Version 1 is kept for the record and not used.
- Judge J2: DeepSeek V4.1 Flash and DeepSeek V4 Pro, three runs per warning, majority decision.
- Repair R1 and R2: three models, one answer per model and prompt.

A fault that stops the program may be repaired only if the repair leaves the rules and prompts as they are; it is then recorded here with its date, reason and a new version number.

## Repairs
- **Version 1.1, 2026-12-17.** Two faults stopped the program on 14 of the 200 study repositories: a submodule in the root folder, whose name the Git library cannot give (13), and a README that is not in UTF-8 (1). The name is now taken from the path, and unreadable characters are replaced as in every other file read. Rules and prompts are unchanged; the README histories and texts of the 20 development repositories are identical with both versions. Files changed: readme_drift/__init__.py, readme_drift/readme_history.py, readme_drift/repository.py. The record and copy of the earlier version are kept.

## Models
The weights of the local model are identified by their digest. The DeepSeek models are hosted: the provider can change them, so the date of every run is reported.

| Model | Identification |
|---|---|
| qwen2.5-coder:7b | local, digest dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364 |
| deepseek-flash | DeepSeek API |
| deepseek-v4-pro | DeepSeek API |

## Software
| Name | Version |
|---|---|
| Python | 3.11.8 |
| Git | 2.43.0 |
| bashlex | 0.18 |
| markdown-it-py | 4.3.0 |
| tree-sitter | 0.27.0 |
| tree-sitter-javascript | 0.25.0 |
| tree-sitter-python | 0.25.0 |
| tree-sitter-typescript | 0.23.2 |

## Files
| File | SHA-256 |
|---|---|
| detect.py | 01b7292cb9273e2106dad9f198de6ca9e186abd23ba18bfa53e6dc5805480ac6 |
| prompts/llm_judge.md | d4353544b9bbcbf66765d0d0a7a93aa07021e2f73d4914425b40878b8594852e |
| prompts/llm_judge_agent.md | 90fb314b04a1c2d1e68ebb857558bac279a8bfcaba3390b0108b4ce9109db9a6 |
| prompts/llm_judge_v2.md | f01c82d3ab2a1a1ffd79c63815657c85e3edc03eb1a893391876ed8544d6513f |
| prompts/llm_repair.md | 2f0aac40bfc2d35298d91d40216adb14bd532a4f1e6f0295b0eed548d29f932f |
| readme_drift/__init__.py | 2fa964ce1feb22bb137cf2685d3a7254bd0bbf9ee6a5463d137cb5fef3126355 |
| readme_drift/agent.py | 94a8e8d3af16ec4b1c2898df8aeeb237abcde3183bef61078ad21b1ac43eb251 |
| readme_drift/checks.py | f61ac41a7c9e4139a62196a897ca42ec62e2ac2108ed7decac5321ebef655c1a |
| readme_drift/claims.py | 307d3fc9e209da5c534124fa13cd53049911ef39d0430d73dc6ca5a6dbf447f8 |
| readme_drift/drift.py | 64ca50871dc1efa40ae9b5f313588d5550914758137348632e4f05bd38f28ac9 |
| readme_drift/evidence.py | 9ef035bb86e91496dc707d4fed409fc018c2a903b943b88c0f9368b51df1867b |
| readme_drift/filters.py | bf5e735cc3866719e10ed2c7870b6f45bb185524eb9d7e8cbef363235d3406d8 |
| readme_drift/judge.py | 9fa80a6d82160f657e7375878afe857108af0ab261a3bb0de956ed97b4a0f2ce |
| readme_drift/links.py | 6d2ab427f7fb013bbd4389ad665641dc5812a355e82c70fefe94a81131fa7803 |
| readme_drift/parser.py | a97d04661c2149f713ab0b36243d20c103cb0f71925379480aaf93c50b79ca01 |
| readme_drift/pipeline.py | 9f79438e5b3f344bee8f8d7d36d40676bf972de6834ea13a13abd29f91b96a90 |
| readme_drift/readme_history.py | ef151e1c42924daa95a9f2b82c8b76c7e44af1ea161fe526be22899a4de74767 |
| readme_drift/repair.py | dba0afadf44120e4609c9f2d1662dc47996975f8872b49e188043582a661a795 |
| readme_drift/replay.py | 12cd4e69ca1fb18c3e89da401971e0c62dd818b4f39ee5c6a2a9c75e576ef377 |
| readme_drift/repository.py | d47919a076eb1ab8fd87a23982d04d497e9457c17b83bd3ddbcb18d648f36b40 |
| readme_drift/storage.py | 717376d1b5d353fc471ee39cc943c12e715d3182cc4b05e7975986332ede975b |
