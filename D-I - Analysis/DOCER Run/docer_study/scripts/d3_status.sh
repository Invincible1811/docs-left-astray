#!/bin/bash
# Progress of the DOCER jobs; when all repositories are finished, packs the results for download.
cd "$(dirname "$0")/.."
total=$(wc -l < study_list.tsv); done=0; failed=(); waiting=()
while IFS=$'\t' read -r name folder sha; do
    if [ -f "results/$folder/DONE" ]; then done=$((done+1))
    elif grep -q "^result=failed" "results/$folder/run_record.txt" 2>/dev/null; then failed+=("$name")
    else waiting+=("$name"); fi
done < study_list.tsv
echo "$done of $total repositories finished."
[ ${#failed[@]} -gt 0 ] && echo "Failed (${#failed[@]}): ${failed[*]}"
[ ${#waiting[@]} -gt 0 ] && [ ${#waiting[@]} -le 10 ] && echo "Not finished: ${waiting[*]}"
echo "jobs running: $(squeue -u "$USER" -n docer -h -t R | wc -l)"
echo "jobs waiting: $(squeue -u "$USER" -n docer -h -t PD | wc -l)"
echo "without a DOCER report (no README.md or no code element): $(grep -l '^report=none' results/*/run_record.txt 2>/dev/null | wc -l)"
if [ "$done" -eq "$total" ]; then
    tar czf docer_results.tar.gz study_list.tsv results/*/run_record.txt results/*/*_all.csv \
        results/*/all_revisions.csv results/*/all_pages.csv 2>/dev/null
    echo "All finished. Packed: $PWD/docer_results.tar.gz ($(du -h docer_results.tar.gz | cut -f1))"
fi
