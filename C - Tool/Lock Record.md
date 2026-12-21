# Lock record

The rules, judges, repair and prompts below are not changed after this date. Check with `python lock.py`.

| | |
|---|---|
| Version | 1.2 |
| Locked | 2026-12-17T16:12:08-05:00 |
| Tests | All 84 tests passed. |
| Fingerprint of all files (SHA-256) | `7070debbe42ad6a6729d08a346259e49432f316db9f6b8142d79fba7e167fcde` |

## Use on the study repositories
- Detection (RQ1, RQ2): rules only, no LLM.
- Judge J1: prompt version 2, three models, three runs per warning, majority decision. Version 1 is kept for the record and not used.
- Judge J2: DeepSeek V4.1 Flash and DeepSeek V4 Pro, three runs per warning, majority decision.
- Repair R1 and R2: three models, one answer per model and prompt.

A fault that stops the program may be repaired only if the repair leaves the rules and prompts as they are; it is then recorded here with its date, reason and a new version number.

## Repairs
- **Version 1.1, 2026-12-17.** Two faults stopped the program on 14 of the 200 study repositories: a submodule in the root folder, whose name the Git library cannot give (13), and a README that is not in UTF-8 (1). The name is now taken from the path, and unreadable characters are replaced as in every other file read. Rules and prompts are unchanged; the README histories and texts of the 20 development repositories are identical with both versions. Files changed: readme_drift/__init__.py, readme_drift/readme_history.py, readme_drift/repository.py. The record and copy of the earlier version are kept.
- **Version 1.2, 2026-12-17.** A README that is not in UTF-8 stopped the program. A scan of every README version of the 200 study repositories (D-I - Analysis/Cluster Run/scripts/scan_encoding.py) found three such versions: one in UTF-16 (iamrahulmahato/master-web-development, commit 856 of 858) and two with an unreadable character (biobakery/MetaPhlAn, 2017). A README marked as UTF-16 is now read as UTF-16, and unreadable characters are replaced. Rules and prompts are unchanged; all 1,043 README versions of the 20 development repositories are read identically. Files changed: readme_drift/__init__.py, readme_drift/claims.py, readme_drift/pipeline.py, readme_drift/repository.py. The record and copy of the earlier version are kept. Only biobakery/MetaPhlAn and iamrahulmahato/master-web-development can be affected and were run again; the results of the earlier version are used for the other repositories.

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
| readme_drift/__init__.py | 345aa2355280da0d11f08977ca452e973bbd87dff906bd11be545e2841491579 |
| readme_drift/agent.py | 94a8e8d3af16ec4b1c2898df8aeeb237abcde3183bef61078ad21b1ac43eb251 |
| readme_drift/checks.py | f61ac41a7c9e4139a62196a897ca42ec62e2ac2108ed7decac5321ebef655c1a |
| readme_drift/claims.py | 405ceb9d8dd265d083bd39818321ca2bfea97c28def49936fc4ea5d5bb5ca812 |
| readme_drift/drift.py | 64ca50871dc1efa40ae9b5f313588d5550914758137348632e4f05bd38f28ac9 |
| readme_drift/evidence.py | 9ef035bb86e91496dc707d4fed409fc018c2a903b943b88c0f9368b51df1867b |
| readme_drift/filters.py | bf5e735cc3866719e10ed2c7870b6f45bb185524eb9d7e8cbef363235d3406d8 |
| readme_drift/judge.py | 9fa80a6d82160f657e7375878afe857108af0ab261a3bb0de956ed97b4a0f2ce |
| readme_drift/links.py | 6d2ab427f7fb013bbd4389ad665641dc5812a355e82c70fefe94a81131fa7803 |
| readme_drift/parser.py | a97d04661c2149f713ab0b36243d20c103cb0f71925379480aaf93c50b79ca01 |
| readme_drift/pipeline.py | acf8450b50fc774e2cd33bf6a992908db32e165c518c9aa59d5b03d15cdc60e2 |
| readme_drift/readme_history.py | ef151e1c42924daa95a9f2b82c8b76c7e44af1ea161fe526be22899a4de74767 |
| readme_drift/repair.py | dba0afadf44120e4609c9f2d1662dc47996975f8872b49e188043582a661a795 |
| readme_drift/replay.py | 12cd4e69ca1fb18c3e89da401971e0c62dd818b4f39ee5c6a2a9c75e576ef377 |
| readme_drift/repository.py | 6ba791240359ecad9a4d7cabffdfd475c18058b560d2b503b0cde583c1348aad |
| readme_drift/storage.py | 717376d1b5d353fc471ee39cc943c12e715d3182cc4b05e7975986332ede975b |

## Amendments
- **2026-12-20, judge selection (plan item 41).** The rule fixed before the study run was to include a judge only if it improves precision without losing true drift. On the 78 labelled study warnings (step 37a) every judge lost at least one true drift. Both researchers agreed, after seeing the results, to include J2 with DeepSeek V4 Pro as the default judge of the tool: it removed 14 of 16 false alarms and lost 1 of 62 true drifts. No file of the tool, rule or prompt is changed; the fingerprint above still applies.

