# README history: evidence and design rules

Prepared 30 November 2026, before the readme_history component is written.

## 1. How the closest studies obtained README history
| Study | Documentation analysed | History traversal | Merge commits | README renames |
|---|---|---|---|---|
| Tan, Wagner & Treude (2024), DOCER | Root `README.md` (exact, case-sensitive name) and wiki pages | First-parent (`git rev-list --first-parent`); snapshot at last README update vs HEAD; extended analysis over all first-parent revisions | Not discussed | Not handled (literal path, no `--follow`) |
| Baek, Krampf & Pradel (2026), READU | All documentation files matching a case-insensitive name pattern (README, INSTALL, USAGE, docs/…), root and subfolders | Default-branch commits, last 1,000 per repository, one parent→commit transition per task | Diff against the first parent (`--diff-merges=first-parent`) | Not stated |
| Gao, Treude & Zahedi (2023), installation instructions | README (identification rule not stated) | README-changing commits found through GH Archive push events | Not stated | Not stated (only repository renames) |
| Gao, Lin, Treude, Gay & Zahedi (2026), LLM README maintenance | Root README | Pull-request level, not commit level | Not applicable | Not stated |

No prior study documents a complete rule set for README identification, case, multiple README files and renames.

## 2. Facts about the tools
- GitHub displays the README from `.github/`, then the root, then `docs/` (GitHub Docs, "About READMEs").
- PyDriller has no first-parent option, and its list of modified files "might be empty if the commit is a merge commit" (PyDriller documentation).
- `git log --follow` follows renames for a single file only and relies on a similarity heuristic (Git documentation).

## 3. Measurements on the 20 development repositories
- 11,230 first-parent commits; 1,043 change the root README.
- **200 of the 1,043 README changes (19%) reach the default branch through a merge commit.** Reading merges with PyDriller's default behaviour could miss them.
- One README rename: mollie/mollie-api-node, `README.mdown` → `README.md` (2017, 100% similar).
- No commit has more than one root README candidate.
- 58 early commits have no root README yet.
- One repository (ManukMinasyan/vue-functional-calendar) had a `.github/README.md` for part of its history, which GitHub would have displayed instead of the root README. Two others have `docs/README.md`, which GitHub ranks below the root.

## 4. Design rules for readme_history
1. **Commits:** the first-parent commits of the default branch, from the `commit_info` table (`git rev-list --first-parent`), oldest first.
2. **Changes per commit:** every commit is compared with its first parent (the first commit with the empty tree), with rename detection, as in READU. This applies equally to ordinary and merge commits.
3. **The README at a commit:** the root file whose name, ignoring case, is `README` with a Markdown extension (`.md`, `.markdown`, `.mdown`, `.mkdn`, `.mkd`); its exact path is recorded case-sensitively. If several qualify, `.md` is preferred, then the alphabetically first name, and the commit is flagged.
4. **Scope:** the root README is analysed at every commit. Commits at which GitHub would have displayed a `.github/README` instead are flagged, not excluded.
5. **A new README version** exists whenever the README's Git blob identifier differs from that at the previous first-parent commit. This captures edits, renames and changes arriving through merges.
6. **Renames:** a change of path between consecutive versions is a rename of the same document. Identity is by role (the root README), not by `git --follow`.
7. **Absence:** commits without a root README are recorded as having none; no claims exist there.

## 5. Agreement with the proposal and the methodology
| Statement | Source | Assessment |
|---|---|---|
| First-parent commits "read with PyDriller" | Methodology §3.3 | Correct in intent; PyDriller cannot select first-parent commits or reliably diff merges. Commits are listed with Git and diffed against the first parent; PyDriller is used only where it adds value. The Method text should say so. |
| "Find the root README, following renames" | Methodology §4 | Correct and necessary (one rename in 20 repositories). |
| History extraction records every commit touching the README or a referenced file | Proposal, data collection | Consistent with rules 1–5. |
| A moved file counts as valid, following Tan et al. | Proposal, Table 9 | Conflicts with the methodology ("the path exists in the repository tree"). To be decided before the path check is built. |
| Resolution categories include "documentation deleted" | Proposal, Table 6 | The database distinguishes only "readme edited" and "claim valid again"; a "claim removed" category should be added when drift events are built. |
| Cloned repositories kept only on university-managed computers | Proposal, Data Management and Ethics | Being addressed by the researchers. |
