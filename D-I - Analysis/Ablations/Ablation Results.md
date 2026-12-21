# Ablation results (step 37)

Study set: 200 repositories; events kept by triage, cause code drift.

## Detector variants

| Detector | Events | Instructions | Repositories with drift | Names the breaking commit |
|---|---|---|---|---|
| D1 full detector | 523 | 493 | 93 of 200 (46.5%) | yes |
| D2 without commit attribution | 2,163 | 2,033 | 180 of 200 (90.0%) | no |
| D3 code names only (DOCER's scope) | 62 | 62 | 19 of 200 (9.5%) | yes |

D2 reports 1,640 events that D1 does not: 1,589 instructions that were already wrong when they were written into the README, and 51 that became wrong at a commit that did not change their evidence file (so no commit can be blamed). Neither kind is drift caused by a code change; a checker without history would report them all. Their precision was not labelled.

D3 keeps the code-name events of D1 only:

| Claim type | D1 events | Kept by D3 |
|---|---|---|
| Install and build | 49 | 0 |
| Command usage | 20 | 0 |
| Code names | 62 | 62 |
| Paths | 92 | 0 |
| Versions | 7 | 0 |
| Environment variables | 28 | 0 |
| Links (internal) | 265 | 0 |
| All | 523 | 62 (11.9%) |

## On the hand-check labels (78 ASTRAY warnings)

| Detector | Warnings | Drift | Precision | Confirmed drift found |
|---|---|---|---|---|
| D1 | 78 | 62 | 0.79 | 62 of 62 |
| D3 | 25 | 14 | 0.56 | 14 of 62 (23%) |

Confirmed drift that D3 loses, by type: Paths 23, Links (internal) 13, Command usage 5, Environment variables 4, Install and build 2, Versions 1.

## Triage rules (D1)

| Rule | Events removed |
|---|---|
| T1 duplicate mention | 65 |
| F1 built-in name | 0 |
| F2 generated file | 17 |
| F3 historical mention | 0 |
| Kept | 523 of 605 |

The triage rules were fixed on the development repositories before the study run; the removed events were not labelled, so the rules' own precision is not measured here.

