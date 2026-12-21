# RQ3 results: detection compared with DOCER (step 31)

Hand check of 150 items from the 193 projects where DOCER finished; key 20261219.

## Agreement between the two researchers

- Drift / No drift: 150 of 150 identical; Cohen's kappa 1.00; Gwet's AC1 1.00.
- Cause: 140 of 150 identical; Cohen's kappa 0.91. Rows with a different cause: 20, 32, 76, 81, 107, 119, 130, 141, 142, 144 (none changes the drift label).

## Labels by group

| Group | Pool | Labelled | Drift | Share (95% Wilson) |
|---|---|---|---|---|
| both | 56 | 56 | 42 | 0.75 (0.62–0.84) |
| proposed only | 346 | 22 | 20 | 0.91 (0.72–0.97) |
| DOCER-only claim | 168 | 11 | 2 | 0.18 (0.05–0.48) |
| DOCER-only item | 1,314 | 11 | 1 | 0.09 (0.02–0.38) |
| neither | 9,445 | 50 | 0 | 0.00 (0.00–0.07) |

## Precision, recall and F1

| Tool | Precision, labelled items (95% Wilson) | Precision, weighted (95% bootstrap) | Recall, weighted | F1, weighted |
|---|---|---|---|---|
| ASTRAY | 62/78 = 0.79 (0.69–0.87) | 0.89 (0.75–0.97) | 0.70 (0.44–1.00) | 0.78 (0.59–0.96) |
| DOCER | 45/78 = 0.58 (0.47–0.68) | 0.12 (0.02–0.32) | 0.38 (0.10–0.61) | 0.19 (0.04–0.42) |

Recall is measured against all drift found in the five groups. The "neither" group had 0 drift in 50 (95% Wilson upper bound 0.071); at that bound the pool of 9,445 would hold up to 674 missed drift events, so recall is an upper estimate. The bootstrap cannot show this uncertainty, because every resample of the "neither" group has no drift.

Recall if the "neither" group held drift at its upper bound: ASTRAY 0.30; DOCER 0.16.

## Breaking commit

- ASTRAY: names the confirmed breaking commit for 62 of 62 confirmed drift claims.
- DOCER: names the confirmed breaking commit for 40 of 44 confirmed drift claims.
- Claims flagged by both tools with different commits: 5. Each was labelled at the earlier of the two commits; the item table lists them.
- For items flagged by one tool, the label was given at that tool's commit, so a "Drift" label confirms the commit by design; "No drift" rows whose note says the text was already wrong before the commit are attribution errors and are counted as false alarms.

## McNemar's exact test (paired claims; DOCER-only items excluded, they are not claims)

| Claims | n | ASTRAY right, DOCER wrong | DOCER right, ASTRAY wrong | Both right | Both wrong | p |
|---|---|---|---|---|---|---|
| Code names (type 3), as in Deliverable 2 | 42 | 6 | 1 | 25 | 10 | 0.125 |
| Code names and paths (types 3–4), as in the matching rule | 76 | 10 | 2 | 50 | 14 | 0.039 |
| Types 1–6 | 104 | 17 | 4 | 69 | 14 | 0.007 |

Unweighted, on the labelled claims. Few claims differ between the tools, so the test has little power.

## Added coverage: confirmed drift by claim type

| Claim type | ASTRAY flagged, drift | DOCER flagged, drift |
|---|---|---|
| 1 install/build | 2 of 3 | 1 of 2 |
| 2 command usage | 5 of 5 | 5 of 5 |
| 3 code names | 14 of 25 | 13 of 28 |
| 4 paths | 23 of 27 | 22 of 28 |
| 5 versions | 1 of 1 | 0 of 0 |
| 6 environment variables | 4 of 4 | 2 of 3 |
| 7 links | 13 of 13 | 1 of 1 |
| DOCER-only items (no claim) | 0 of 0 | 1 of 11 |

Counts on the labelled items, unweighted.

