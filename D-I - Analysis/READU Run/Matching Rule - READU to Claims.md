# Step 32. Matching rule: READU alerts to the labelled items

Status: drafted on 19 December 2026, agreed by both researchers and locked on 19 December 2026 (date and SHA-256 of this file in `Matching Rule - Lock Record.md`), before READU was run on any study commit. READU's source code was read to learn its output format; READU has not been run.

## 1. What is run
- **Tool.** READU, the artifact of Baek, Krampf & Pradel (2026), `github.com/sola-st/readu`, through its published Docker image. The image digest and the repository commit are recorded on the day of the run. READU's code, prompts and stages (commit filter, internal and external consistency checkers, alert judge, repair) are not changed.
- **Model.** READU's default model, DeepSeek V4 Flash, is no longer served by the DeepSeek API. Its successor, DeepSeek V4.1 Flash, is passed with `--model` and `--filter-model` for every stage, through the DeepSeek API. This is the same substitution used for the judges and repairs of this study, and it is reported as a deviation.
- **Commits.** READU checks one commit against its first parent, as in its paper. It is run once on each distinct commit of the 150 hand-check items: the labelled commit of each item (`position` in `rq3_items.csv`), which is the breaking commit for flagged items and the sampled commit for the "neither" items. This gives 119 commits in 76 repositories. It is not run on the full history, which READU's per-commit cost (about 47 s and US$0.0066 per commit in its paper) makes impractical across 219,792 commits.
- **Failures.** A commit whose run stops with an error is run once more. If it fails again, it is a **READU failure**. Its items count as not flagged by READU in the main results, and are left out in a sensitivity check.

## 2. Units
- **Item**: one of the 150 hand-check items, with its claim text (or DOCER element), its README file, its README line at the labelled commit, and its label (Drift / No drift) from step 30.
- **READU alert**: one alert in READU's final result for a commit (`alert_judge.json`, after the judge): a short description and its affected locations, each a file name and line numbers. READU reports alerts only where it finds a README bug introduced by the commit.
- If the commit filter stops the commit, or the final result says that there is no README bug, the commit has no alerts.

## 3. Match
An alert of commit c matches an item of the same repository at commit c by one of two rules:
- **L, location.** One of the alert's locations is the item's README file, and one of its line numbers is the item's README line at c, or the line just before or after it. One line of tolerance allows for counting differences in multi-line claims.
- **T, text.** The item's text, with enclosing backticks and leading and trailing white space removed, appears in the alert's description. This applies only when the text has at least four characters. Matching is case-sensitive.

The main results use L and T together. Results with L alone are reported as a sensitivity check. Each match records the rule that produced it.

## 4. Verdict per item
- READU flags an item if at least one alert of its commit matches it.
- Precision, recall and F1 of READU are computed on the same labels and in the same way as for ASTRAY and DOCER in step 31: unweighted on the labelled items, and weighted by the sampling groups of step 29.
- McNemar's exact test compares READU with ASTRAY on the 150 items.
- READU names no breaking commit of its own. Because it is run only on the labelled commit, its flag already refers to that commit.

## 5. READU alerts that match no item
Alerts at the 119 commits that match no item, for example about other README lines or other documents, are counted and described by location and kind. They are not labelled, because they lie outside the sample drawn in step 29. The report states that READU's precision is measured only on the labelled items.

## 6. Limits stated in advance
- READU reads all README-like documents, while the items lie in the README files that ASTRAY parses. Alerts in other documents can only fall under section 5.
- READU uses an LLM and is not deterministic, even at a fixed setting. Each commit is run once, as in the READU paper's main evaluation. The run date, model and token cost are reported.
- The DeepSeek models may have seen some of the projects in training.

## 7. After locking
The rule is not changed after READU's results are opened. A necessary change is recorded as a dated amendment with its reason, and the results under the original rule are reported as well.

## 8. Implementation check
The script that applies this rule is tested before use on constructed READU results covering each case above: a location match on the line and one line away, a text match, a text of fewer than four characters, an alert in another document, a commit stopped by the filter, a result without a README bug, and a failed run.
