# Eligibility Checklist

Repositories are screened in the shuffled order of `shuffled_frame.csv` (seed 20261129). A repository is eligible only if it meets every criterion; the first criterion it fails is recorded as the reason for exclusion. Screening stops when 200 repositories are eligible (study set); the next 20 eligible repositories form the development set.

## Part 1: Criteria applied by the SEART search (export of 29 November 2026)
| # | Criterion | How it was applied |
|---|---|---|
| 1 | Main language Python, JavaScript or TypeScript | One SEART search per language |
| 2 | At least 100 stars | SEART "Number of Stars", minimum 100 |
| 3 | At least 200 commits | SEART "Number of Commits", minimum 200 |
| 4 | A commit in the past 12 months | SEART "Last Commit Between" 29/11/2025 – 29/11/2026 |
| 5 | Not a fork | SEART "Exclude Forks" |
| 6 | Has a licence | SEART "Has License" |

Values for criteria 2–4 are taken as recorded by SEART on the export date.

## Part 2: Criteria checked on GitHub by `check_eligibility.py`
| # | Criterion | Rule | Excluded if |
|---|---|---|---|
| 7 | Still available | The GitHub API returns the repository | Deleted or private (HTTP 404) |
| 8 | Not archived | GitHub `archived` = false | Archived |
| 9 | Not a fork | GitHub `fork` = false | Fork |
| 10 | Main language unchanged | GitHub main language is Python, JavaScript or TypeScript | Main language now another language |
| 11 | OSI-approved licence | The licence GitHub identifies (SPDX identifier) is OSI-approved on the SPDX licence list | Not OSI-approved, or not identified by GitHub (NOASSERTION) |
| 12 | README in the root | GitHub's README is in the repository root | No README, or README only in a subfolder |
| 13 | README in Markdown | Extension `.md`, `.markdown`, `.mdown`, `.mkdn` or `.mkd` | `.rst`, `.org`, `.txt`, no extension, others |
| 14 | At least one code block | markdown-it-py finds at least one fenced or indented code block | No code block (HTML `<pre>`/`<code>` is not counted) |
| 15 | README in English | All three conditions of the English rule hold | Any condition fails |

**English rule (criterion 15).** Code blocks, inline code, HTML tags, image and badge text, link targets and URLs are removed first. In the remaining prose:
- (a) more than half of the letters are Latin-script letters;
- (b) common English function words (the, and, of, to, is, for, with, you, this, that, are, your, from, will, can, be, it, on, by, if, or, use, install, should, have, not, which, when, how, using, run) make up at least 5% of the Latin-script words;
- (c) these English words outnumber the common function words of Spanish, Portuguese, French, German and Italian.

Calibration: among the 350 Markdown READMEs of the first 369 shuffled repositories, non-English READMEs that met condition (a) scored at most 0.8% on condition (b); English READMEs scored at least 5.9%.

## Part 3: Handling rules
| # | Rule |
|---|---|
| 16 | A repository renamed since the export is kept under its current name; the SEART name is recorded beside it. |
| 17 | If two entries are the same repository (same GitHub identifier after a rename), only the first counts. |
| 18 | Every decision and its reason are saved in `eligibility_results.csv`; GitHub's responses are stored in `cache/`, so that a re-run gives the same result. |

## Threats to validity arising from the criteria
- Licences GitHub cannot identify (NOASSERTION) are excluded, although some are OSI-approved licences with non-standard wording.
- Only Markdown READMEs are included, because the parser reads Markdown; this under-represents projects, mostly in Python, with reStructuredText READMEs.
- The English thresholds were set on the same READMEs to which they were applied; the gap between the groups (0.8% vs 5.9%) is reported.
