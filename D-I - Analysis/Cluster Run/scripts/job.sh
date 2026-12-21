#!/bin/bash
#SBATCH --job-name=readme-drift
#SBATCH --cpus-per-task=2
#SBATCH --output=logs/%A_%a.txt
# One repository per job; started by 4_submit.sh.
set -eo pipefail
cd "$SLURM_SUBMIT_DIR"
module load python/3.11
source venv/bin/activate
export PYTHONUTF8=1
python scripts/study_run.py detect "$(sed -n "${SLURM_ARRAY_TASK_ID}p" "$1")"
