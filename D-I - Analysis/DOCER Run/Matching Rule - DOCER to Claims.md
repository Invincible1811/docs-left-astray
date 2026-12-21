# Step 28. Matching rule: DOCER warnings to claims

Status: drafted on 18 December 2026, agreed by both researchers and locked on 19 December 2026 (date and SHA-256 of this file in `Matching Rule - Lock Record.md`), before any DOCER result of the study set was opened. At the time of drafting, no study result had been opened, apart from one output row of one project seen during the one-project setup trial on 18 December 2026.

## 1. Units
- **Claim**: one row of the `claim` table: one text in one README, with all its positions (`presence`) and its interval from `first_seen_commit` to `last_seen_commit`.
- **Proposed-tool warning**: a drift event of detector D1 with `triage = 'kept'` and `cause = 'code drift'`. Events still open or rejected by triage are not warnings.
- **DOCER element**: one row of DOCER's report `<owner>_<name>_all.csv`. Columns `rev_1 … rev_N` give, per first-parent revision, the number of instances in the code (a number), `-` (the README does not mention the element) or `.` (there is no `README.md`).
- **DOCER warning**: a revision r where the element's count is 0, the README mentions it (the cell is not `-` or `.`), and the element had a positive count at an earlier revision. This is DOCER's own extended definition. Each unbroken run of such zero revisions is one warning. Its **breaking revision** is the first revision of the run, converted to a commit SHA with `all_revisions.csv`. If the count drops to zero, rises again and drops again, that gives two warnings.

## 2. Text match
A DOCER element E matches a claim C of the same repository by one of two rules:
- **M1, exact.** norm(E) = norm(text of C). norm removes enclosing backticks and leading and trailing white space. Matching is case-sensitive, as in DOCER.
- **M2, token.** norm(E) equals one whole token of C's text, where tokens are separated by white space. Example: the element `requirements.txt` and the claim `pip install -r requirements.txt`.

The main results use M1 and M2 together. Results with M1 alone are reported as a sensitivity check. Each match records which rule produced it.

## 3. Location and time match
- **Same file.** DOCER reads only a root file named exactly `README.md`. A claim whose `readme_path` is not `README.md` cannot be matched. It counts as not flagged by DOCER and is marked "outside DOCER's scope". Results are reported with and without these claims.
- **Same period.** A DOCER warning applies to C only if its breaking revision lies between C's `first_seen_commit` and `last_seen_commit`, both included, in first-parent order. This ensures both tools speak about the same README text.

## 4. Verdict per claim
- DOCER flags C if at least one matching warning applies to it. The proposed tool flags C if it has at least one proposed-tool warning.
- One element can match several claims (the same text in several places of the README); the warning then applies to each of them. A claim that matches several elements is flagged if any of them has a warning.
- Each claim falls in one stratum for step 29: **proposed only**, **DOCER only**, **both** or **neither**.

## 5. DOCER warnings that match no claim
DOCER also extracts text that the proposed parser does not turn into a claim (for example, names in prose). Each such warning, grouped by repository and element, becomes a **DOCER-only item**. Its location is the first line of `README.md` that contains the element at the breaking revision. These items join the DOCER-only stratum of step 29 and are labelled in the same way as claims. Without them, DOCER's precision would be judged only on text the proposed tool had already chosen.

## 6. Commit agreement
For claims flagged by both tools, the record states whether DOCER's breaking commit equals the proposed tool's breaking commit, and otherwise the distance between them in first-parent commits. This is reported, but it does not affect the verdict.

## 7. Comparison sets
- **A. All claims except links (claim types 1 to 6).** Links are excluded because DOCER removed its URL pattern, and links are external evidence.
- **B. Code names and paths only (types 3 and 4)**, which both tools check. This is the main like-for-like comparison. The code-names-only detector D3 is reported next to D1 here.

On types 1, 2, 5 and 6, DOCER's low recall is reported as a difference in **coverage**, not in accuracy.

## 8. After locking
The rule is not changed after DOCER's results are opened. A necessary change is recorded as a dated amendment with its reason, and the results under the original rule are reported as well.

## 9. Implementation check
The script that applies this rule is tested before use on constructed DOCER tables covering each case above: a single drop to zero, drop–rise–drop, `-` and `.` cells, M1 and M2 matches, a claim outside `README.md`, a warning outside the claim's period, and an unmatched element.
