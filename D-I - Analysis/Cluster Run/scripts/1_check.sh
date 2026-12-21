#!/bin/bash
# Show what this cluster offers. Changes nothing.
echo "== Cluster: $(hostname -f)"
echo "== Job accounts"; sacctmgr -nP show associations user="$USER" format=Account,Partition 2>/dev/null | sort -u
echo "== Storage"; (command -v diskusage_report >/dev/null && diskusage_report) || df -h "$HOME" "$SCRATCH"
echo "== Scratch folder: ${SCRATCH:-$HOME/scratch}"
echo "== Python 3.11"; module -t avail python/3.11 2>&1 | grep -i "python/3.11"
echo "== Git: $(git --version)"
echo "== Node types"; sinfo -o "%P %l %c %m" 2>/dev/null | head -15
