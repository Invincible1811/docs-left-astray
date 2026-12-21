#!/bin/bash
# Compare the results of an earlier version with the present ones. Changes nothing.
# Usage: bash scripts/6_compare.sh results_1.0
set -eo pipefail
cd "$(dirname "$0")/.."
module load python/3.11
[ -d "${1:?folder of the earlier results}" ] || { echo "No folder $1."; exit 1; }
python scripts/study_run.py compare "$1"
