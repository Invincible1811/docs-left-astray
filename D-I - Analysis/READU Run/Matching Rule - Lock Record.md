# READU matching rule: lock record

- File: `Matching Rule - READU to Claims.md`
- Locked: 19 December 2026, after agreement by both researchers. The only edit after agreement is the status line, which records the lock.
- SHA-256: `b5d6e9f23103f116193622da8bd6a787e72403f56f2cb62f491486e2f57c4833`
- At locking, READU had not been run on any study commit; its source code had been read only to learn its output format.

Check: `shasum -a 256 "Matching Rule - READU to Claims.md"` must print the value above. Any later change is a dated amendment (section 7 of the rule), recorded below.

## Run record

- Image: `ghcr.io/doehyunbaek/readu@sha256:bb887064e132192b6e95f8f50ffbe6c3f67feac86c28828b3374ce2efd1a12e7`, run unchanged. It is published for linux/amd64 only and ran under Docker Desktop's x86 emulation on an Apple-silicon laptop.
- Model: `deepseek/deepseek-flash` (DeepSeek V4.1 Flash) for both `--model` and `--filter-model`, through the DeepSeek API.
- Dates: 19 December 2026, 20:39 UTC, to 20 December 2026, 00:28 UTC. About 3.6 hours of run time over 142 attempts.
- Commits: 119. On the first pass, 96 finished (77 completed, 19 stopped by READU's commit filter). One laptop restart during the first pass interrupted a run; the interrupted commit was run again from the start.
- Retries: 23 commits stopped in the judge step with `response_validation_error` (the model returned no valid JSON). The first version of the run script checked only the pipeline status, which READU still sets to "completed" in this case, so it did not retry them. The script was corrected to treat a judge error as a stopped run, and the 23 were given the one retry in section 1 of the rule. 15 finished; 8 failed again and are READU failures.
- Tokens, all stages: 99.0 million input (81.3 million served from cache) and 2.35 million output.
- Cost: the DeepSeek balance went from US$8.48 before the run to US$3.58 after it, so the run cost US$4.90, about US$0.041 per commit (US$0.035 per attempt). The single trial commit before the run is not included.

## Amendments

None.
