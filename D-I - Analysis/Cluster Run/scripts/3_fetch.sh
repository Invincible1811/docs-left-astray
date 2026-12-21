#!/bin/bash
# Copy repositories from GitHub, one after another. Run on the login node.
# Usage: bash scripts/3_fetch.sh trial | study      (safe to repeat; finished ones are skipped)
set -eo pipefail
cd "$(dirname "$0")/.."
module load python/3.11
python scripts/study_run.py fetch "${1:?trial or study}"
