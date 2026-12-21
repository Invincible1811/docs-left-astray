# Docs Left Astray: Replication Package

This package accompanies the final report *Docs Left Astray: Detecting and Repairing Documentation Drift in GitHub README Files*. It contains the data, scripts, figures and tables needed to check and repeat the study of README drift in 200 GitHub projects (79 Python, 81 TypeScript, 40 JavaScript), and the ASTRAY detector built for it.

## What is included and what is not

The package follows one rule: **it publishes references, never README text**. The READMEs belong to the projects that wrote them, so the package identifies every repository, commit and README line by name, hash and GitHub link, and anyone can open the original text on GitHub or rebuild it with the scripts.

| Included | Not included, and why |
|---|---|
| Sampling frame, screening results and the 200 + 20 selected repositories | Cloned repositories and the study database (`study.db`): they contain README text; the scripts recreate both |
| Snapshot commit of every repository (`B - Collection/clone_log.csv`) | Raw result archives of the cluster, DOCER and READU runs: they quote README lines |
| The ASTRAY tool, its three locked versions and lock records | The label and marking sheets used by the researchers: they contain README text; their labels and marks are given here as text-free CSV files |
| Results of every research question as CSV and Markdown | The free-text explanations of the LLM judges and the text of the proposed repairs |
| Hand-check labels and repair marks of both researchers, without text | The studies cited in the report (copyrighted; see the report's reference list) |
| All analysis scripts, the figure script and the seven figures | |


## Folder structure

The folders keep the names used during the study, so that every script finds its inputs by the same relative path.

```
A - Sample/            sampling: SEART exports and search filters, shuffled frame, eligibility screening,
                       study set (200) and development set (20), sampling record
B - Collection/        cloning log with snapshot commits, language bytes, database schema, scripts
C - Tool/              ASTRAY: readme_drift package, detect.py, judge.py, repair.py, astray.py (one-link tool),
                       prompts, tests, locked versions 1.0 to 1.2 with lock records, annotation guide
D-I - Analysis/
  Cluster Run/         scripts used to run the locked tool on the study set on a Slurm cluster
  RQ1 RQ2/             prevalence and persistence: rq1_rq2.py, rq1_by_type.csv, rq2_events.csv, results
  DOCER Run/           DOCER baseline: cluster scripts, matching rule and its lock record, matching output
  READU Run/           READU baseline: run and scoring scripts, matching rule, per-item results
  Hand Check/          RQ3: sample draw, pools, key, both researchers' labels (text-free), rq3_items.csv, results
  LLM Judges/          judge runs J1 and J2: decisions, labels and costs per item, scripts, results
  RQ4 Repair/          RQ4: answers (text-free), both researchers' marks (text-free), scripts, results
  Ablations/           D1 versus D2 and D3: script and results
  Run Cost/            Slurm accounting records of the runs
J - Write-up/          final report (Word, and LaTeX in the ACM sigconf format), slides, make_figures.py, Figures 1 to 7
run_pipeline.py        runs the sampling and collection stages in order
verify_results.py      recomputes the main human-labelled results from this package alone
requirements.txt       Python packages and versions
```

## Requirements

- Python 3.11.8 and the packages in `requirements.txt` (`python -m venv .venv`, then `.venv/bin/pip install -r requirements.txt`).
- Git, and an authenticated GitHub CLI (`gh`) for the screening and language stages.
- For the figures: matplotlib 3.8.
- For RQ4 scoring: nltk with WordNet and scipy.
- For the LLM judge and repair steps: a DeepSeek API key, read from the environment variable `DEEPSEEK_API_KEY` (on macOS, `C - Tool/save_key.sh` stores it in the Keychain instead). Qwen2.5-Coder-7B runs locally.
- For the baselines: DOCER from https://github.com/wesleytanws/DOCER (tag v1.0.0) and the READU container named in `D-I - Analysis/READU Run/image.txt` (Docker).

## How to use the package

### 1. Check the main results (a few seconds, standard library only)

```
python verify_results.py
```

This recomputes, from the text-free CSV files, the agreement of the two researchers on the 150 hand-checked items (Cohen's kappa 0.82 for the drift label, 0.91 for the cause), the weighted precision, recall and F1 of ASTRAY (0.89, 0.70, 0.78) and DOCER (0.12, 0.38, 0.19), the agreement on the 77 marked repairs (kappa 0.58), and the correct repairs out of 31 per model and prompt after discussion (DeepSeek V4.1 Flash 27 and 14, DeepSeek V4 Pro 27 and 15, Qwen2.5-Coder-7B 21 and 16).

### 2. Redraw the figures

```
cd "J - Write-up"
python make_figures.py
```

Figure 4 is drawn from `D-I - Analysis/RQ1 RQ2/rq1_by_type.csv`; the other figures use the numbers in the result files.

### 3. Repeat the study

1. **Sample and collect.** Place the three SEART exports in `A - Sample/seart_exports/` (already included; filters in `A - Sample/sampling_record.txt`) and run `python run_pipeline.py`. The shuffle is seeded, so the same 200 study and 20 development repositories are selected. To repeat the study exactly, check each clone out at the snapshot commit in `B - Collection/clone_log.csv`; repositories may have been deleted or renamed since December 2026.
2. **Run the locked detector.** Unpack `C - Tool/Locked Tool - 1.2.zip` (its hashes are in `C - Tool/Lock Record.md`) and run `python "C - Tool/detect.py" --set study`. The study run took 16 hours on a Slurm cluster; the scripts in `D-I - Analysis/Cluster Run/scripts/` split it into one job per repository. `python "C - Tool/detect.py" --repo owner/name` runs a single repository.
3. **RQ1 and RQ2.** `python "D-I - Analysis/RQ1 RQ2/rq1_rq2.py"` reads the rebuilt database and writes the prevalence and persistence results.
4. **RQ3.** Run DOCER with the scripts in `D-I - Analysis/DOCER Run/docer_study/` (replace `def-ACCOUNT` with a cluster account), match its warnings with `match_docer.py`, and draw the hand-check sample with `D-I - Analysis/Hand Check/draw_sample.py` (seeded, key 20261219). `rq3_results.py` scores the labels. READU is run and scored with the scripts in `D-I - Analysis/READU Run/`.
5. **LLM judges, RQ4 and ablations.** `run_judges.py` and `score_judges.py` in `LLM Judges/`, `run_repairs.py` and `score_repairs.py` in `RQ4 Repair/`, and `ablations.py` in `Ablations/`. Model answers can vary between runs, which is why each judge decision is the majority of three runs.

The scoring scripts in steps 4 and 5 read the label and marking sheets that the drawing scripts create, which contain README text. A repeated study creates and fills its own sheets; the labels and marks of this study are in the text-free CSV files, which `verify_results.py` reads.

### 4. Try the tool on any repository

```
python "C - Tool/astray.py" https://github.com/OWNER/NAME --runs 3 --max 3 --open
```

This clones the repository, runs the detector, asks the LLM judge three times about each warning, proposes up to three repairs and writes an HTML report to `C - Tool/Reports/`. Use `--max 0` for detection only (no API key needed). The tool never changes the repository; accepted repairs are written to a patch file for the maintainers.

## Key files

| File | Content |
|---|---|
| `A - Sample/study_set.csv` | The 200 study repositories with language, licence, stars and snapshot commit |
| `A - Sample/eligibility_results.csv` | Screening result and exclusion reason for each of the 369 screened repositories |
| `D-I - Analysis/RQ1 RQ2/rq2_events.csv` | The 523 drift events: claim type, breaking and fixing commit, days and commits open, how each ended |
| `D-I - Analysis/Hand Check/Labels - Both Researchers (text-free).csv` | Both researchers' labels and causes for the 150 items, with links to the README lines |
| `D-I - Analysis/Hand Check/rq3_items.csv` | Agreed label and the flags of ASTRAY and DOCER for each item |
| `D-I - Analysis/DOCER Run/Matching 2026-12-19/claim_verdicts.csv` | ASTRAY and DOCER verdicts for every claim under the locked matching rule |
| `D-I - Analysis/READU Run/readu_items.csv` | READU's verdict for each hand-checked item |
| `D-I - Analysis/LLM Judges/J2 - pro.csv` | Decisions of the selected judge for each item, with tokens and time |
| `D-I - Analysis/RQ4 Repair/Marks - Both Researchers (text-free).csv` | Both researchers' marks of the 77 repairs, agreed and lenient marks |
| `D-I - Analysis/RQ4 Repair/Repairs - Answers (text-free).csv` | The 186 model answers: model, prompt, action and cost |

Each analysis folder also has a Markdown file with the full results (`RQ1 RQ2 Results.md`, `RQ3 Results.md`, `READU Results.md`, `Judge Results.md`, `RQ4 Results.md`, `Ablation Results.md`).

## Supplementary analysis: ASTRAY on the DOCER dataset

`D-I - Analysis/DOCER Dataset Sample/` runs ASTRAY on the dataset published with DOCER (Tan et al., 2024; DOCER v1.0.0, https://doi.org/10.5281/zenodo.7384588, MIT licence). Download and unzip that release into `References/DOCER dataset/`; only the project lists, status files and `report/*/outdated/` reports are used. `References/DOCER dataset/readme_findings_projects.csv` lists the 62 projects with DOCER findings in the root README and the 16 Python, JavaScript and TypeScript projects run. `run_sample.py` checks each project at the commit DOCER analysed with the locked tool (no LLM); `compare.py` writes `findings.csv`, `astray_open_drift.csv` and `Comparison Results.md`. The per-project reports are not included because they quote README text. The write-up is `J - Write-up/Docs Left Astray - ASTRAY on the DOCER Dataset.pdf`; its results are automatic and not yet hand-labelled.

## Licence

- **Code** (all `.py` and `.sh` files, the ASTRAY tool and its prompts): MIT License, see [LICENSE](LICENSE).
- **Data, figures and documents** produced by this study (CSV and Markdown results, figures, report and slides): [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
- **Third-party material** keeps the terms of its source: the SEART GitHub Search exports and the repository metadata taken from GitHub, and the open-source projects named in the data, which remain under their own licences.

When using this package, please cite the final report: *Docs Left Astray: Detecting and Repairing Documentation Drift in GitHub README Files* (2026), https://github.com/Invincible1811/docs-left-astray.
