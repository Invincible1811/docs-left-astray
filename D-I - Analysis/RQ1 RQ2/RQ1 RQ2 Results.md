# RQ1 and RQ2 results (steps 22–26a)

Study set: 200 repositories (TypeScript 81, Python 79, JavaScript 40). Drift = events of the locked detector D1 kept after triage, cause code drift: 523 events on 493 claims in 93 repositories. Denominator: 17,495 internal claims (external claims, 8,755, are set apart).

## RQ1. Prevalence

### Repositories with drift (step 22)

| | Repositories | Share (95% Wilson) | Precision-adjusted share |
|---|---|---|---|
| At any point in history | 93 of 200 | 46.5% (39.7%–53.4%) | 44.9% (42.5%–46.1%) |
| At the latest commit (still open) | 24 of 200 | 12.0% (8.2%–17.2%) | 11.1% (9.8%–11.7%) |

The adjusted share is the expected share of repositories with at least one true drift event, if each event is true with probability equal to D1's weighted precision (0.89; range from its 95% interval 0.75–0.97), events independent.

| Language | Repositories | With drift in history | With drift at the latest commit |
|---|---|---|---|
| JavaScript | 40 | 15 (37.5%, 24.2%–53.0%) | 3 (7.5%, 2.6%–19.9%) |
| Python | 79 | 43 (54.4%, 43.5%–65.0%) | 12 (15.2%, 8.9%–24.7%) |
| TypeScript | 81 | 35 (43.2%, 33.0%–54.1%) | 9 (11.1%, 6.0%–19.8%) |

Language × drift in history: chi-square 3.65, df 2, p = 0.161, Cramér's V 0.14.

Concentration: a repository with drift has a median of 2 events; the five with the most hold 31.4% of all events (the largest 49), and three repositories hold 39.6% of the link events. Per-type rates are therefore given with intervals from resampling repositories.

### Drift by claim type (step 23)

| Claim type | Internal claims | Claims with drift | Rate (95% bootstrap) | Adjusted rate | Events | Still open | Repositories |
|---|---|---|---|---|---|---|---|
| Install/build | 1,497 | 47 | 3.1% (1.8%–4.7%) | 2.8% | 49 | 3 | 22 |
| Command usage | 2,207 | 20 | 0.9% (0.3%–1.8%) | 0.8% | 20 | 0 | 9 |
| Code names | 4,481 | 62 | 1.4% (0.6%–2.4%) | 1.2% | 62 | 16 | 19 |
| Paths | 2,145 | 89 | 4.1% (2.4%–6.1%) | 3.7% | 92 | 4 | 31 |
| Versions | 84 | 7 | 8.3% (2.0%–14.8%) | 7.4% | 7 | 2 | 5 |
| Environment variables | 549 | 27 | 4.9% (1.4%–10.3%) | 4.4% | 28 | 5 | 9 |
| Links (internal) | 6,532 | 241 | 3.7% (2.6%–4.9%) | 3.3% | 265 | 19 | 50 |
| **All** | 17,495 | 493 | 2.8% | 2.5% | 523 | 49 | 93 |

Adjusted rate = rate × D1's weighted precision. Precision was estimated over all types together; the hand check is too small for per-type precision.

Drifted claims by claim type and language:

| Claim type | JavaScript | Python | TypeScript |
|---|---|---|---|
| Code names | 4 | 16 | 42 |
| Command usage | 1 | 18 | 1 |
| Environment variables | 4 | 3 | 20 |
| Install/build | 17 | 8 | 22 |
| Links (internal) | 10 | 150 | 81 |
| Paths | 10 | 51 | 28 |
| Versions | 2 | 5 | 0 |

Chi-square of claim type by language: 119.94, df 12, p = 0.0000, Cramér's V 0.35 (6 of 21 expected counts below 5).

Drift rate by claim type and language (claims with drift / internal claims):

| Claim type | JavaScript | Python | TypeScript |
|---|---|---|---|
| Code names | 4/815 (0.5%) | 16/1885 (0.8%) | 42/1781 (2.4%) |
| Command usage | 1/100 (1.0%) | 18/1433 (1.3%) | 1/674 (0.1%) |
| Environment variables | 4/26 (15.4%) | 3/337 (0.9%) | 20/186 (10.8%) |
| Install/build | 17/234 (7.3%) | 8/518 (1.5%) | 22/745 (3.0%) |
| Links (internal) | 10/681 (1.5%) | 150/3185 (4.7%) | 81/2666 (3.0%) |
| Paths | 10/238 (4.2%) | 51/1238 (4.1%) | 28/669 (4.2%) |
| Versions | 2/8 (25.0%) | 5/59 (8.5%) | 0/17 (0.0%) |

## RQ2. Persistence

523 events: 474 fixed, 49 still open at the latest commit (censored). No minimum duration is applied: every event the detector kept counts, however short.

How fixed events ended:

- readme line removed: 269 (56.8%)
- readme edited: 104 (21.9%)
- claim valid again: 101 (21.3%)

### Time to fix, Kaplan–Meier (steps 25–26)

| Group | Events | Open | Median days (95% CI) | Median commits | Still open after 30 days | after 365 days |
|---|---|---|---|---|---|---|
| All | 523 | 49 | 4.2 (2.6–7.8) | 16.0 | 31.8% | 12.5% |
| Install/build | 49 | 3 | 11.2 (0.8–107.6) | 12.0 | 46.9% | 22.4% |
| Command usage | 20 | 0 | 1.5 (0.0–3.0) | 3.0 | 10.0% | 0.0% |
| Code names | 62 | 16 | 0.8 (0.4–4.2) | 4.0 | 34.6% | 24.0% |
| Paths | 92 | 4 | 2.6 (1.3–2.7) | 16.0 | 16.8% | 6.1% |
| Versions | 7 | 2 | 473.7 (8.4–1217.0) | 131.0 | 83.3% | 50.0% |
| Environment variables | 28 | 5 | 24.8 (15.0–34.5) | 39.0 | 46.4% | 17.9% |
| Links (internal) | 265 | 19 | 7.4 (3.1–13.9) | 18.0 | 32.4% | 9.9% |
| JavaScript | 49 | 8 | 8.4 (1.2–107.6) | 25.0 | 46.9% | 22.4% |
| Python | 276 | 12 | 2.7 (2.0–4.2) | 13.0 | 21.3% | 6.8% |
| TypeScript | 198 | 29 | 14.3 (4.3–24.8) | 21.0 | 42.7% | 17.9% |

Log-rank test across claim types: chi-square 27.32, df 6, p = 0.0001.
Log-rank test across languages: chi-square 26.43, df 2, p = 0.0000.

### Effect sizes on fixed events (step 26a)

Mann–Whitney U on days to fix, Cliff's delta (positive: first group takes longer), Holm-adjusted p.

**Claim types** (pairs with at least 5 fixed events in each group):

| Pair | n | U | p (Holm) | Cliff's delta |
|---|---|---|---|---|
| Install/build vs Command usage | 46 / 20 | 610 | 0.264 | +0.33 (small) |
| Install/build vs Code names | 46 / 46 | 1342 | 0.264 | +0.27 (small) |
| Install/build vs Paths | 46 / 88 | 2105 | 1.000 | +0.04 (negligible) |
| Install/build vs Versions | 46 / 5 | 44 | 0.264 | -0.62 (large) |
| Install/build vs Environment variables | 46 / 23 | 504 | 1.000 | -0.05 (negligible) |
| Install/build vs Links (internal) | 46 / 246 | 6414 | 0.748 | +0.13 (negligible) |
| Command usage vs Code names | 20 / 46 | 452 | 1.000 | -0.02 (negligible) |
| Command usage vs Paths | 20 / 88 | 593 | 0.264 | -0.33 (small) |
| Command usage vs Versions | 20 / 5 | 3 | 0.024 | -0.94 (large) |
| Command usage vs Environment variables | 20 / 23 | 88 | 0.010 | -0.62 (large) |
| Command usage vs Links (internal) | 20 / 246 | 1756 | 0.264 | -0.29 (small) |
| Code names vs Paths | 46 / 88 | 1105 | 0.000 | -0.45 (medium) |
| Code names vs Versions | 46 / 5 | 10 | 0.014 | -0.91 (large) |
| Code names vs Environment variables | 46 / 23 | 226 | 0.002 | -0.57 (large) |
| Code names vs Links (internal) | 46 / 246 | 4647 | 0.324 | -0.18 (small) |
| Paths vs Versions | 88 / 5 | 36 | 0.026 | -0.84 (large) |
| Paths vs Environment variables | 88 / 23 | 551 | 0.014 | -0.46 (medium) |
| Paths vs Links (internal) | 88 / 246 | 10764 | 1.000 | -0.01 (negligible) |
| Versions vs Environment variables | 5 / 23 | 96 | 0.264 | +0.67 (large) |
| Versions vs Links (internal) | 5 / 246 | 1100 | 0.035 | +0.79 (large) |
| Environment variables vs Links (internal) | 23 / 246 | 3670 | 0.236 | +0.30 (small) |

**Languages** (pairs with at least 5 fixed events in each group):

| Pair | n | U | p (Holm) | Cliff's delta |
|---|---|---|---|---|
| JavaScript vs Python | 41 / 264 | 5552 | 1.000 | +0.03 (negligible) |
| JavaScript vs TypeScript | 41 / 169 | 3696 | 1.000 | +0.07 (negligible) |
| Python vs TypeScript | 264 / 169 | 20442 | 0.425 | -0.08 (negligible) |

