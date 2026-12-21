# RQ4 results: repair (step 36)

186 answers (31 events × 2 prompts × 3 models); 77 different edits marked blind by both researchers. Unsure counts as incorrect; answers without an edit count as not correct.

## Agreement before discussion

- Three marks (correct, incorrect, unsure): 62 of 77 identical, Cohen's kappa 0.58.
- Correct versus not: 62 of 77 identical, Cohen's kappa 0.58.
- Rows that differ: P002, P005, P012, P015, P031, P032, P037, P038, P042, P046, P053, P062, P070, P074, P076; written to Marks - Disagreements.xlsx for discussion (15 agreed so far).

## Correct repairs per model and prompt (before discussion)

| Model | Prompt | Edits | No edit | Correct of 31 (95% Wilson) |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | R1 | 29 | 2 | 27 (87%, 71–95%) |
| DeepSeek V4.1 Flash | R2 | 19 | 12 | 13 (42%, 26–59%) |
| DeepSeek V4 Pro | R1 | 31 | 0 | 26 (84%, 67–93%) |
| DeepSeek V4 Pro | R2 | 23 | 8 | 15 (48%, 32–65%) |
| Qwen2.5-Coder-7B | R1 | 30 | 1 | 21 (68%, 50–81%) |
| Qwen2.5-Coder-7B | R2 | 30 | 1 | 16 (52%, 35–68%) |

R1 against R2 on the same events (McNemar's exact test):

| Model | R1 only correct | R2 only correct | both | p |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 14 | 0 | 13 | 0.000 |
| DeepSeek V4 Pro | 11 | 0 | 15 | 0.001 |
| Qwen2.5-Coder-7B | 7 | 2 | 14 | 0.180 |

## Correct repairs per model and prompt (after discussion)

| Model | Prompt | Edits | No edit | Correct of 31 (95% Wilson) |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | R1 | 29 | 2 | 27 (87%, 71–95%) |
| DeepSeek V4.1 Flash | R2 | 19 | 12 | 14 (45%, 29–62%) |
| DeepSeek V4 Pro | R1 | 31 | 0 | 27 (87%, 71–95%) |
| DeepSeek V4 Pro | R2 | 23 | 8 | 15 (48%, 32–65%) |
| Qwen2.5-Coder-7B | R1 | 30 | 1 | 21 (68%, 50–81%) |
| Qwen2.5-Coder-7B | R2 | 30 | 1 | 16 (52%, 35–68%) |

R1 against R2 on the same events (McNemar's exact test):

| Model | R1 only correct | R2 only correct | both | p |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 14 | 1 | 13 | 0.001 |
| DeepSeek V4 Pro | 12 | 0 | 15 | 0.000 |
| Qwen2.5-Coder-7B | 7 | 2 | 14 | 0.180 |

## Correct repairs per model and prompt (after discussion, lenient bound: rows still disputed counted correct)

| Model | Prompt | Edits | No edit | Correct of 31 (95% Wilson) |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | R1 | 29 | 2 | 29 (94%, 79–98%) |
| DeepSeek V4.1 Flash | R2 | 19 | 12 | 16 (52%, 35–68%) |
| DeepSeek V4 Pro | R1 | 31 | 0 | 30 (97%, 84–99%) |
| DeepSeek V4 Pro | R2 | 23 | 8 | 18 (58%, 41–74%) |
| Qwen2.5-Coder-7B | R1 | 30 | 1 | 21 (68%, 50–81%) |
| Qwen2.5-Coder-7B | R2 | 30 | 1 | 16 (52%, 35–68%) |

R1 against R2 on the same events (McNemar's exact test):

| Model | R1 only correct | R2 only correct | both | p |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 13 | 0 | 16 | 0.000 |
| DeepSeek V4 Pro | 13 | 1 | 17 | 0.002 |
| Qwen2.5-Coder-7B | 7 | 2 | 14 | 0.180 |

## Failure types (both researchers' marks counted)

- Still wrong: 19
- Invented: 16
- Removed too much: 12
- Broken formatting: 8

## Automatic scores against the developers' fix

| Model | Prompt | Exact match | METEOR | Token F1 |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | R1 | 0.00 | 0.37 | 0.41 |
| DeepSeek V4.1 Flash | R2 | 0.00 | 0.37 | 0.40 |
| DeepSeek V4 Pro | R1 | 0.03 | 0.37 | 0.41 |
| DeepSeek V4 Pro | R2 | 0.00 | 0.37 | 0.41 |
| Qwen2.5-Coder-7B | R1 | 0.00 | 0.34 | 0.39 |
| Qwen2.5-Coder-7B | R2 | 0.00 | 0.35 | 0.39 |
| Baseline: unchanged outdated lines | – | 0.00 | 0.39 | 0.42 |

Like for like, as in Lee et al. (2025): the block of README lines that the developers' fix changed is compared before and after. Each model's edit is applied inside the developers' old block, and the result is compared with the developers' new block; without an edit, the block stays as it was (the baseline). 11 edits lie outside the developers' block and are scored as no edit. A developers' fix can rewrite more than the instruction, months later, so a correct repair can score low; the blind marks are the main result.

