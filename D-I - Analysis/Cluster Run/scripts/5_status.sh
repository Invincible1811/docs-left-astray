#!/bin/bash
# Show how many repositories are finished. When all are done, pack the results.
# Usage: bash scripts/5_status.sh trial | study
cd "$(dirname "$0")/.."
module load python/3.11
python scripts/study_run.py status "${1:?trial or study}"
squeue -u "$USER" -n readme-drift -h -t running  | wc -l | xargs echo "jobs running:"
squeue -u "$USER" -n readme-drift -h -r -t pending | wc -l | xargs echo "jobs waiting:"
