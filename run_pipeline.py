"""Run the data pipeline of the README drift study in order.

Purpose
    A single entry point that runs each stage of the study in sequence. Every
    stage remains a separate script that can also be run and inspected on its own.

Stages
    shuffle      A - Sample/scripts/shuffle_repositories.py
                 combine the SEART exports and order them reproducibly
    eligibility  A - Sample/scripts/check_eligibility.py
                 screen the shuffled frame; select 200 study and 20 development repositories
    clone        B - Collection/scripts/clone_repositories.py  (development, then study)
                 clone every selected repository with full history
    languages    B - Collection/scripts/get_language_bytes.py
                 retrieve bytes per language from the GitHub REST API
    database     B - Collection/scripts/create_database.py
                 create the study database and load the repository-level data
    masterlist   A - Sample/scripts/build_master_list.py
                 one list of every repository in the frame, with the stage it reached

Prerequisite
    The three SEART exports in A - Sample/seart_exports/ (retrieved manually from
    https://seart-ghs.si.usi.ch; search filters in A - Sample/sampling_record.txt).
    The eligibility and language stages require an authenticated GitHub CLI.

Usage
    python run_pipeline.py                     run all stages
    python run_pipeline.py clone languages     run only the named stages, in pipeline order
    python run_pipeline.py --list              list the stages

The pipeline stops at the first stage that fails.
"""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent

STAGES = [
    ("shuffle", "A - Sample/scripts/shuffle_repositories.py", []),
    ("eligibility", "A - Sample/scripts/check_eligibility.py", []),
    ("clone", "B - Collection/scripts/clone_repositories.py", ["development"]),
    ("clone", "B - Collection/scripts/clone_repositories.py", ["study"]),
    ("languages", "B - Collection/scripts/get_language_bytes.py", []),
    ("database", "B - Collection/scripts/create_database.py", []),
    ("masterlist", "A - Sample/scripts/build_master_list.py", []),
]
names = list(dict.fromkeys(name for name, _, _ in STAGES))

args = sys.argv[1:]
if args == ["--list"]:
    print("\n".join(names))
    sys.exit(0)
unknown = [a for a in args if a not in names]
if unknown:
    sys.exit(f"Unknown stage(s): {', '.join(unknown)}. Stages: {', '.join(names)}")
selected = set(args) or set(names)

for name, script, script_args in STAGES:
    if name not in selected:
        continue
    label = " ".join([name, *script_args])
    print(f"\n=== {label} ===", flush=True)
    result = subprocess.run([sys.executable, str(root / script), *script_args], cwd=root)
    if result.returncode != 0:
        sys.exit(f"\nStage '{label}' failed (exit code {result.returncode}); pipeline stopped.")
print("\nAll selected stages completed.")
