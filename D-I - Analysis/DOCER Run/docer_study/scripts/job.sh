#!/bin/bash
#SBATCH --job-name=docer
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/%A_%a.txt
# DOCER's extended analysis on one repository; started by d2_submit.sh.
set -uo pipefail
cd "$SLURM_SUBMIT_DIR"
HERE="$PWD"; DOCER="$SCRATCH/docer"; REPOS="$SCRATCH/readme_study/repositories"; TAG=v1.0.0
IFS=$'\t' read -r name folder sha < <(sed -n "${SLURM_ARRAY_TASK_ID}p" "$1")
out="$HERE/results/$folder"; work="${SLURM_TMPDIR:-/tmp}/docer_${SLURM_JOB_ID}"
rm -rf "$out" "$work"; mkdir -p "$out" "$work"
fail() { echo "FAILED $name: $1"; echo "result=failed: $1" >> "$out/run_record.txt"; rm -rf "$work"; exit 1; }
{ echo "repository=$name"; echo "frozen_commit=$sha"; echo "docer=$TAG $(git -C "$DOCER" rev-parse "$TAG^{commit}")"
  echo "node=$(hostname)"; echo "started=$(date -Iseconds)"; } > "$out/run_record.txt"

git -C "$DOCER" archive "$TAG" | tar -x -C "$work" || fail "DOCER files"
git clone -q --no-checkout "$REPOS/$folder.git" "$work/dataset/$name/repo" || fail "copy"
git -C "$work/dataset/$name/repo" checkout -q "$sha" || fail "checkout"
[ "$(git -C "$work/dataset/$name/repo" rev-parse HEAD)" = "$sha" ] || fail "not the frozen commit"
printf '%s\n' "$name" > "$work/new_projects.txt"

module load python/3.11
source "$HOME/docer_env/bin/activate"
{ echo "pandas=$(python -c 'import pandas; print(pandas.__version__)')"; echo "parallel=$(parallel --version | head -1)"; } >> "$out/run_record.txt"
cd "$work"
start=$(date +%s)
bash src/extended_analysis.sh > "$out/analysis_log.txt" 2>&1 || fail "extended_analysis.sh, see analysis_log.txt"
python src/extended_report.py > "$out/report_log.txt" 2>&1 || fail "extended_report.py, see report_log.txt"
echo "seconds=$(( $(date +%s) - start ))" >> "$out/run_record.txt"
cp output/"$name"/all_*.csv "$out/" || fail "no output tables"
report="report/new/extended/${name//\//_}_all.csv"
if [ -f "$report" ]; then cp "$report" "$out/"; echo "report=yes" >> "$out/run_record.txt"
else echo "report=none (no README.md in the history, or no code element)" >> "$out/run_record.txt"; fi
echo "commits=$(git -C "dataset/$name/repo" rev-list --first-parent --count HEAD)" >> "$out/run_record.txt"
echo "finished=$(date -Iseconds)" >> "$out/run_record.txt"
touch "$out/DONE"
cd "$HERE"; rm -rf "$work"
echo "Finished $name"
