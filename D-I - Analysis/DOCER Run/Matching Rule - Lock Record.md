# Matching rule: lock record

- File: `Matching Rule - DOCER to Claims.md`
- Locked: 19 December 2026, after agreement by both researchers.
- SHA-256: `cede770d0788a10909e74eba78761bfe6a7c2dd1d6a688925e034d2408d9fb26`
- At locking, no DOCER result of the study set had been opened (apart from the one row of the setup trial noted in the rule).

Check: `shasum -a 256 "Matching Rule - DOCER to Claims.md"` must print the value above. Any later change is a dated amendment (section 8 of the rule), recorded below.

## Run notes

- DOCER results are matched in batches as projects finish. Each project is matched on its own, so adding later projects does not change earlier results.
- A project counts as finished when its `run_record.txt` has a `finished=` line. Projects whose DOCER job did not finish within its time limit are reported as DOCER time-outs and are left out of the comparison.

## Amendments

- 19 December 2026: McNemar's test is also reported on code names alone (type 3), as stated in Deliverable 2, next to the comparison set B (types 3 and 4) of section 7. Reason: Deliverable 2 and this rule named different sets. Nothing is removed; the rule's text and fingerprint are unchanged.
