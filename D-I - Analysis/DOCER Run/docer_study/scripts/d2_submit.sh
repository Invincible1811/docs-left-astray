#!/bin/bash
# Send one DOCER job per repository that has no finished result.
# Usage: bash scripts/d2_submit.sh ACCOUNT [hours, default 24] [memory, default 8G]
set -eo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs results
: > pending.tmp
while IFS=$'\t' read -r name folder sha; do
    [ -f "results/$folder/DONE" ] || printf '%s\t%s\t%s\n' "$name" "$folder" "$sha" >> pending.tmp
done < study_list.tsv
n=$(wc -l < pending.tmp)
[ "$n" -gt 0 ] || { echo "Nothing to run."; rm pending.tmp; exit 0; }
list="logs/list_$(date +%Y%m%d_%H%M%S).tsv"; mv pending.tmp "$list"
sbatch --account="${1:?account, e.g. def-ACCOUNT}" --time="${2:-24}:00:00" --mem="${3:-8G}" \
       --array="1-$n%50" scripts/job.sh "$list"
echo "$n repositories. Progress: bash scripts/d3_status.sh"
