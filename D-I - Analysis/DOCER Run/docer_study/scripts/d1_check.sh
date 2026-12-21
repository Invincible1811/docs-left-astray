#!/bin/bash
# Check DOCER, the Python environment for its report script, and the repositories. Changes nothing
# except creating the Python environment if it is missing.
set -eo pipefail
cd "$(dirname "$0")/.."
DOCER="$SCRATCH/docer"; REPOS="$SCRATCH/readme_study/repositories"; ENV="$HOME/docer_env"
TAG=v1.0.0; COMMIT=c95eaf143e17bc4f46e80b54a327c127a3977499
[ "$(git -C "$DOCER" rev-parse "$TAG^{commit}")" = "$COMMIT" ] && echo "DOCER: tag $TAG at ${COMMIT:0:7}"
for f in src/extended_analysis.sh src/extended_report.py regex_list.txt; do
    git -C "$DOCER" cat-file -e "$TAG:$f" || { echo "DOCER: $f missing"; exit 1; }
done
module load python/3.11
if [ ! -d "$ENV" ]; then
    virtualenv --no-download "$ENV"
    "$ENV/bin/pip" install --no-index "pandas==1.5.3" "numpy<2"
fi
echo "Python environment: $("$ENV/bin/python" -c 'import pandas, numpy; print("pandas", pandas.__version__, "numpy", numpy.__version__)')"
echo "GNU Parallel: $(parallel --version | head -1)"
missing=0
while IFS=$'\t' read -r name folder sha; do
    git -C "$REPOS/$folder.git" cat-file -e "$sha^{commit}" 2>/dev/null || { echo "  missing: $name"; missing=$((missing+1)); }
done < study_list.tsv
echo "Repositories with their frozen commit: $(( $(wc -l < study_list.tsv) - missing )) of $(wc -l < study_list.tsv)"
