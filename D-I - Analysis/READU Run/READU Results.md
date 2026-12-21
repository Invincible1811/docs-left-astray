# READU results (step 32)

119 commits run; READU failures: 8 (antoninoLorenzo/AI-OPS 756a437d3ba8, hossein-zare/react-native-dropdown-picker fcb0d817f234, oculus42/short-uuid 98bcda701ced, srdjan/react-multistep 3681eb8caf24, vinta/hal-9000 1033b7825e83, mortennordbye/homelab 094669788bc5, aws-samples/sample-OpenClaw-on-AWS-with-Bedrock 2f1a1209da06, lobehub/lobe-chat-agents b86057cdb1e6).

## Labels flagged by READU, by group

| Group | Labelled | Flagged by READU | Flagged and drift | Drift not flagged |
|---|---|---|---|---|
| both | 56 | 33 | 30 | 12 |
| proposed only | 22 | 19 | 18 | 2 |
| DOCER-only claim | 11 | 4 | 1 | 1 |
| DOCER-only item | 11 | 1 | 0 | 1 |
| neither | 50 | 1 | 0 | 0 |

## Main result (matches L and T)

| Tool | Flagged | Drift | Precision, labelled (95% Wilson) | Precision, weighted (95% bootstrap) | Recall, weighted | F1, weighted |
|---|---|---|---|---|---|---|
| READU | 58 | 49 | 0.84 (0.73–0.92) | 0.47 (0.27–0.91) | 0.65 (0.38–0.97) | 0.54 (0.35–0.86) |
| ASTRAY | 78 | 62 | 0.79 (0.69–0.87) | 0.89 (0.75–0.97) | 0.70 (0.44–1.00) | 0.78 (0.59–0.96) |

McNemar's exact test on 150 items: ASTRAY right and READU wrong 19, READU right and ASTRAY wrong 13, p = 0.377.

## Sensitivity: location matches (L) only

| Tool | Flagged | Drift | Precision, labelled (95% Wilson) | Precision, weighted (95% bootstrap) | Recall, weighted | F1, weighted |
|---|---|---|---|---|---|---|
| READU | 56 | 49 | 0.88 (0.76–0.94) | 0.84 (0.70–0.96) | 0.65 (0.38–0.97) | 0.73 (0.51–0.93) |
| ASTRAY | 78 | 62 | 0.79 (0.69–0.87) | 0.89 (0.75–0.97) | 0.70 (0.44–1.00) | 0.78 (0.59–0.96) |

McNemar's exact test on 150 items: ASTRAY right and READU wrong 17, READU right and ASTRAY wrong 13, p = 0.585.

## Sensitivity: READU failures left out

| Tool | Flagged | Drift | Precision, labelled (95% Wilson) | Precision, weighted (95% bootstrap) | Recall, weighted | F1, weighted |
|---|---|---|---|---|---|---|
| READU | 58 | 49 | 0.84 (0.73–0.92) | 0.46 (0.26–0.91) | 0.64 (0.38–0.98) | 0.54 (0.36–0.89) |
| ASTRAY | 73 | 60 | 0.82 (0.72–0.89) | 0.89 (0.75–0.98) | 0.67 (0.43–1.00) | 0.76 (0.58–0.97) |

McNemar's exact test on 141 items: ASTRAY right and READU wrong 17, READU right and ASTRAY wrong 10, p = 0.248.

## Match rules used

L 25, L+T 24, L L+T 7, T 2

## READU alerts that match no item

121 of 173 alerts: in a root README.md 59, in other files only 62. Not labelled (rule section 5).

