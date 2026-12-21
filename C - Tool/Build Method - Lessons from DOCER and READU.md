# Build method: how DOCER and READU were built, and how each detector step follows them

Sources: Tan, Wagner & Treude (2024), Empirical Software Engineering 29:5, Sections 3–5; Baek, Krampf & Pradel (2026), arXiv:2607.15780, Sections II–IV. Both PDFs are in References/Guide studies.

## 1. How Tan et al. built DOCER
| Stage | What they did | Practice worth copying |
|---|---|---|
| 1. Identify documentation | Root README.md and wiki pages in formats GitHub renders; two datasets fixed on a stated date (20 June 2022) | Fix the document set and the collection date before building |
| 2. Pilot with the original method | Extracted code elements with the existing regex list of Treude et al. (2014); both authors annotated the same 50 random items (free-marginal kappa 0.92) | Start from a published method, run it on a small sample, label the output by two people, measure agreement |
| 3. Refine from the pilot | Three documented changes: add backtick text; do not add code blocks (long text rarely matches); remove the URL pattern; tighten groupings so spaces are not captured. Final list published as Table 1 and in the appendix | Every rule change is justified by observed errors and written down |
| 4. Define "outdated" precisely | Outdated = the element had at least one source instance when the documentation was last updated and zero now, while still in the documentation (Table 2). Matching is whole-word, case-sensitive, exact (git grep) | One explicit, testable definition with a truth table |
| 5. Pre-empt a known false-warning source | File paths rarely appear in code, so every suffix of every repository path counts as an instance | Anticipate systematic false warnings and handle them by rule |
| 6. Link documentation to code in time | Each documentation version is linked to the most recent code revision before it (Figure 6) | State exactly which code revision each documentation version is checked against |
| 7. Extend to the whole history | Symbolic state per revision: dot = document absent, dash = reference absent, 0 = referenced but no instance, N = N instances. The first definition failed on a delete-then-restore case, so "outdated" was redefined as a positive number anywhere before a zero | Design an explicit state encoding; test it on edge cases and revise the definition when a case breaks it |
| 8. Produce an inspectable report | Table of counts per element and revision (Table 6) | Output that a person can audit line by line |
| 9. Define false positives in writing | Five criteria: identical duplicate content, common words or abbreviations, URLs, HTML or text files, matches in comments | Written labelling criteria before labelling |
| 10. Run at scale and record failures | Clone failures and time-outs reported (8 + 1 projects) | Report every repository that could not be analysed |
| 11. Validate with developers | 19 instances reported in 15 projects; outcomes reported (5 fixed, 4 positive, 4 false positive, 7 no reply) | External validation of real warnings |

## 2. How Baek et al. built READU
| Stage | What they did | Practice worth copying |
|---|---|---|
| 1. Frame the problem | README bugs lack an executable oracle, so detection is framed as consistency checking against another source of truth; two written definitions (internal and external inconsistency) | Define precisely what counts as a bug and what the source of truth is |
| 2. Cheap filter first | Commit filter: deterministic pass if a README-like file changed (case-insensitive path pattern), otherwise one high-recall LLM call; merges diffed against the first parent | Restrict expensive checks to commits that can matter; handle merges explicitly |
| 3. Separate checkers by evidence | Internal checker (repository code, configuration, other documentation) and external checker (curl, npm view, registries), each returning located alerts (documentation lines and contradicting evidence) | Every warning carries the documentation location and the contradicting evidence |
| 4. Learn from failed designs | Restricting each checker to its own scope reduced recall, so both report and a judge triages | Record design alternatives that were tried and why they were rejected |
| 5. Final triage | Alert judge rejects speculative, unsupported, unrelated or pre-existing alerts and merges duplicates; precision rose from 60% to 75% (ablation) | Count only drift introduced by the commit; measure each component's effect by ablation |
| 6. Repair | Patch limited to the alerts, minimal edits | Keep repair separate from detection |
| 7. Benchmark | Six repositories, the 1,000 most recent default-branch commits each, fixed date window | Fixed, stated evaluation window |
| 8. Labelling | Calibration round (219 detection, 60 repair labels), rubric refined, then final agreement measured (AC1 0.853 and 0.848) | Calibrate labellers and revise the rubric before final labels |
| 9. Error analysis | False positives categorised: pre-existing 32, misread semantics 18, intentionally non-exhaustive 14, benign wording 12, wrong external evidence 5 | Classify every false warning; turn categories into filters |
| 10. Developer feedback | 66 bugs reported; 44 confirmed; 26 fixed | External validation |

## 3. Practices adopted for each detector step
| Step | Component | Practices adopted |
|---|---|---|
| 11 | README history | Fixed document definition (root README, case-sensitive path); merges compared with the first parent (READU); explicit state per commit, including "README absent" (Tan's dot); rename handling written as a rule; tested against known counts |
| 12 | Parser | Start from the published extraction method (Tan Table 1 for inline code), then add code blocks and commands; pilot on development READMEs; every change to extraction rules justified and logged |
| 13 | Claims | Written definition of each of the seven claim types with positive and negative examples; placeholder rules written before use; two-person pilot labelling of a small sample with agreement measured |
| 14 | Checks | One explicit, testable definition of "invalid" per claim type, with a truth table as in Tan Table 2; whole-word, case-sensitive matching; anticipated false-warning sources handled by rule (e.g. path variants) |
| 15 | Evidence | Every check returns the documentation location and the contradicting evidence (READU) |
| 16 | Re-checking | Documentation version linked to an exact code revision (Tan Figure 6); checks only at commits that change the README or evidence (READU filter idea, deterministic) |
| 17 | Drift events | Explicit state encoding per commit (Tan's symbols); attribution rule counts only drift introduced by the commit (READU judge criterion) and handles delete-and-restore cases; resolution modes recorded |
| 18 | External links | Kept separate from code drift, as READU separates internal and external evidence |
| 19 | Filters and freeze | Written false-warning criteria (Tan) and categorised errors (READU) turned into filters; each filter justified by observed cases; ablation to show each filter's effect; rules frozen and versioned |
| All | Reporting | Repositories that fail or time out are reported; design alternatives and rejected options are recorded; an auditable report per repository |

## 4. Decisions (30 November 2026)
- Detection uses no LLM. A rule-based triage stage (introduced by the commit, complete evidence, frozen filters, no duplicates) replaces READU's LLM alert judge; rejected warnings are kept with their reason, and the triage is evaluated by ablation for both removed false warnings and lost true drift.
- Repair (Qwen2.5-Coder-7B-Instruct) adopts four elements of READU: its prompt policy (minimal, tied to the claim, preserve style and terminology, no unrelated edits, no removal of useful content); structured output (summary and exact replacement lines); the correct / incorrect / unsure rating with unsure counted as incorrect; and its four failure categories (incomplete, wrong replacement, no usable repair, overly destructive). Repository-exploring agents and paid models are not adopted; evaluation against developers' later fixes is retained.
- The GitHub Action is kept as a demonstration and not claimed as a contribution; the replication package adds an optional Dockerfile.
- Scope note for the report: READU found 228 of its 244 true positives outside the root README; drift in other documentation files is outside this study's scope and is reported as a threat to validity and as future work.
- An LLM-judge experiment is added (D4): the rule-based detector's warnings, and only these, are passed to a local LLM judge (Qwen2.5-Coder-7B-Instruct, temperature 0, fixed seed) using READU's judging criteria (introduced by the commit, supported by the evidence, not speculative, not a duplicate). D4 is compared with the rule-based detector (D1) on the same 300 labelled claims. Detection for RQ1 and RQ2 remains rule-based, because an LLM over the full history (219,792 first-parent commits; about 47 s and $0.0066 per commit in READU) is not feasible and not reproducible.

## 5. Changes to the decisions (17 December 2026)
These replace the matching points of section 4; the other points stand.
- Models: hosted paid models are adopted next to the local one. Qwen2.5-Coder-7B confirmed nearly every warning as a judge (14 of 30 correct with prompt version 2; DeepSeek V4.1 Flash 29, DeepSeek V4 Pro 30). V4.1 Flash is the successor of the model used by READU, which the provider no longer serves.
- Judges: two forms are compared, a single call with the evidence given (J1, D4) and an agent that gathers its own evidence with read-only tools (J2, D5). The agent investigates; it does not change the repository.
- Repair: all three models write repairs, in a single call, with the evidence diff (R1) and without it (R2). READU's failure categories are adapted to still wrong, invented, removed too much and broken formatting; answers without a usable repair are counted separately. Unsure counts as incorrect.
- Unchanged: detection for RQ1 and RQ2 is rule-based and uses no LLM.
