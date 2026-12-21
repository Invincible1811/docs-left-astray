#!/bin/bash
# Resends, once, every repository whose DOCER job ran out of memory, with 128 GB and 32 CPUs.
cd "$(dirname "$0")/.."
list="logs/resend_$(date +%Y%m%d_%H%M%S).tsv"; : > "$list"
while IFS=$'\t' read -r name folder sha; do
    r="results/$folder"
    grep -q "^result=failed" "$r/run_record.txt" 2>/dev/null || continue
    [ -f "$r/RESENT" ] && { echo "$name: already resent, waiting to start"; continue; }
    last=$(grep -l "FAILED $name:" logs/*.txt 2>/dev/null | xargs -r ls -t | head -1)
    if [ -n "$last" ] && grep -q "oom_kill" "$last"; then
        printf '%s\t%s\t%s\n' "$name" "$folder" "$sha" >> "$list"; echo "$name: out of memory, resending"
    else echo "$name: failed for another reason, not resent (see its log)"; fi
done < study_list.tsv
n=$(wc -l < "$list" | tr -d " ")
[ "$n" -gt 0 ] || { echo "Nothing to resend."; rm -f "$list"; exit 0; }
sbatch --account=def-ACCOUNT --time=72:00:00 --mem=128G --cpus-per-task=32 --array=1-"$n" scripts/job.sh "$list" || exit 1
while IFS=$'\t' read -r name folder sha; do touch "results/$folder/RESENT"; done < "$list"
echo "$n resent."
