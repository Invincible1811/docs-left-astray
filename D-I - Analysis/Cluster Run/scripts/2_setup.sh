#!/bin/bash
# Prepare Python with the locked package versions, then check the lock and the tests.
# Run once on the login node.
set -eo pipefail
cd "$(dirname "$0")/.."
module load python/3.11
[ -d venv ] || virtualenv --no-download venv 2>/dev/null || python -m venv venv
source venv/bin/activate
pip install --quiet -r requirements.txt
export PYTHONUTF8=1
cd "project/C - Tool"
python lock.py
python test_detector.py | tail -1
pip freeze | grep -iE "bashlex|markdown-it|tree.sitter|gitpython"
