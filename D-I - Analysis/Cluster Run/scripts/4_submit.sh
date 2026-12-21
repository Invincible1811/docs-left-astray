#!/bin/bash
# Send the detector jobs to the queue, one per repository that has no result yet.
# Usage: bash scripts/4_submit.sh trial | study | "owner/name owner/name" [account] [hours] [memory]
set -eo pipefail
cd "$(dirname "$0")/.."
module load python/3.11
mkdir -p logs results
python scripts/study_run.py pending "${1:?trial or study}" > pending.tmp
n=$(wc -l < pending.tmp)
[ "$n" -gt 0 ] || { echo "Nothing to run."; rm pending.tmp; exit 0; }
list="logs/list_$(date +%Y%m%d_%H%M%S).txt"; mv pending.tmp "$list"
sbatch ${2:+--account="$2"} --time="${3:-12}:00:00" --mem="${4:-8G}" --array="1-$n%50" scripts/job.sh "$list"
echo "$n repositories. Progress: bash scripts/5_status.sh study"
