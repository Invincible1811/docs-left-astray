# LLM judges on the labelled ASTRAY warnings (step 37a)

| Detector | Warnings | Drift kept | Drift lost | False alarms removed | Precision, labelled (95% Wilson) | Precision, weighted (95% bootstrap) | Recall, weighted | F1, weighted | McNemar against D1 |
|---|---|---|---|---|---|---|---|---|---|
| D1, ASTRAY | 78 | 62 | 0 | 0 | 0.79 (0.69–0.87) | 0.89 (0.75–0.97) | 0.70 (0.44–1.00) | 0.78 (0.59–0.96) | – |
| D4, J1 Qwen2.5-Coder-7B | 73 | 58 | 4 | 1 | 0.79 (0.69–0.87) | 0.87 (0.72–0.97) | 0.61 (0.32–1.00) | 0.72 (0.46–0.94) | 1 vs 4, p = 0.375 |
| D4, J1 DeepSeek V4.1 Flash | 59 | 56 | 6 | 13 | 0.95 (0.86–0.98) | 0.95 (0.83–1.00) | 0.63 (0.33–0.99) | 0.76 (0.49–0.99) | 13 vs 6, p = 0.167 |
| D4, J1 DeepSeek V4 Pro | 68 | 61 | 1 | 9 | 0.90 (0.80–0.95) | 0.94 (0.83–1.00) | 0.70 (0.44–1.00) | 0.80 (0.60–0.99) | 9 vs 1, p = 0.021 |
| D5, J2 DeepSeek V4.1 Flash | 62 | 60 | 2 | 14 | 0.97 (0.89–0.99) | 0.95 (0.85–1.00) | 0.70 (0.44–1.00) | 0.81 (0.60–1.00) | 14 vs 2, p = 0.004 |
| D5, J2 DeepSeek V4 Pro | 63 | 61 | 1 | 14 | 0.97 (0.89–0.99) | 0.96 (0.85–1.00) | 0.70 (0.44–1.00) | 0.81 (0.60–1.00) | 14 vs 1, p = 0.001 |

McNemar: false alarms the judge removed (judge right, D1 wrong) against drift it rejected (D1 right, judge wrong), on the 150 items.

## Calls, cost and agreement

| Run | Warnings done | Three calls agree | No usable decision | Tool calls per run, mean | Input tokens | Output tokens | Seconds per call, median |
|---|---|---|---|---|---|---|---|
| D4 J1 qwen | 78 of 78 | 78 | 0 | 0.0 | 473,361 | 18,194 | 15.8 |
| D4 J1 flash | 78 of 78 | 69 | 0 | 0.0 | 499,878 | 153,843 | 1.9 |
| D4 J1 pro | 78 of 78 | 76 | 0 | 0.0 | 511,812 | 264,338 | 7.2 |
| D5 J2 flash | 78 of 78 | 73 | 0 | 7.6 | 5,867,916 | 417,606 | 7.4 |
| D5 J2 pro | 78 of 78 | 75 | 0 | 8.5 | 5,653,481 | 472,393 | 16.2 |

## Decisions by claim type (drift kept / drift; false alarms removed / false alarms)

| Run | type 1 | type 2 | type 3 | type 4 | type 5 | type 6 | type 7 |
|---|---|---|---|---|---|---|---|
| D4 J1 qwen | 2/2; 0/1 | 5/5; 0/0 | 14/14; 1/11 | 22/23; 0/4 | 1/1; 0/0 | 2/4; 0/0 | 12/13; 0/0 |
| D4 J1 flash | 2/2; 1/1 | 4/5; 0/0 | 12/14; 9/11 | 22/23; 3/4 | 1/1; 0/0 | 2/4; 0/0 | 13/13; 0/0 |
| D4 J1 pro | 2/2; 1/1 | 5/5; 0/0 | 14/14; 5/11 | 22/23; 3/4 | 1/1; 0/0 | 4/4; 0/0 | 13/13; 0/0 |
| D5 J2 flash | 2/2; 1/1 | 5/5; 0/0 | 13/14; 10/11 | 22/23; 3/4 | 1/1; 0/0 | 4/4; 0/0 | 13/13; 0/0 |
| D5 J2 pro | 2/2; 1/1 | 5/5; 0/0 | 14/14; 10/11 | 22/23; 3/4 | 1/1; 0/0 | 4/4; 0/0 | 13/13; 0/0 |
