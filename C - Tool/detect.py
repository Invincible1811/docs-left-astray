"""Run the README drift detector.

Usage
    python "C - Tool/detect.py" --set development
    python "C - Tool/detect.py" --set study
    python "C - Tool/detect.py" --repo owner/name

The detector is applied to the development set while its rules are built, and
to the study set only after the rules are frozen. Components are added to the
run as they are completed; the list of components is in readme_drift/__init__.py.

Components run
    readme_history   README versions per first-parent commit -> readme_version,
                     readme_flag
    parser           pieces of every README version (code blocks, commands,
                     inline code, links) -> readme_piece
    claims           checkable instructions of seven kinds, followed across README
                     versions -> claim
    evidence         the file that makes each internal instruction true
                     -> claim.evidence_file
    replay           every internal instruction checked at the commits where its
                     validity can change -> check_result
    drift            drift events under the commit-attribution rule (D1), without
                     attribution (D2) and for code names only (D3) -> drift_event
    filters          triage of every drift event (kept, or the rule rejecting it)
                     -> drift_event.triage
    --review         writes the kept D1 events of the selected repositories, with
                     their number of duplicates, to C - Tool/Review - <set> Warnings.csv
    links            external links of the latest README version, requested in
                     round 1 or 2 (--links 1, --links 2) -> link_request
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from readme_drift import __version__, links, pipeline, repository, storage  # noqa: E402

parser = argparse.ArgumentParser(description="README drift detector")
group = parser.add_mutually_exclusive_group(required=True)
group.add_argument("--set", choices=["development", "study"], dest="sample_set")
group.add_argument("--repo", help="a single repository, owner/name")
parser.add_argument("--review", action="store_true",
                    help="only write the review sheet of the D1 drift events")
parser.add_argument("--links", type=int, choices=[1, 2],
                    help="only request the external links (round 1 or 2)")
args = parser.parse_args()

repos = repository.load(sample_set=args.sample_set, name=args.repo)
if not repos:
    sys.exit("No matching repository in the study database.")

if args.review:
    path = storage.write_review(storage.connect(), repos,
                                Path(__file__).resolve().parent / f"Review - {(args.sample_set or 'one repository').capitalize()} Warnings.csv")
    print(f"Saved: {path.name}")
    sys.exit()

if args.links:
    summary = links.run_round(repos, args.links)
    print(f"External links, round {args.links}: " +
          ", ".join(f"{k} {v}" for k, v in sorted(summary.items())))
    print("Saved: link_request table in B - Collection/database/study.db")
    sys.exit()

print(f"readme_drift {__version__}: {len(repos)} repositories\n")
print(f"{'repository':<42} {'commits':>7} {'versions':>8} {'via merge':>9} "
      f"{'renamed':>7} {'no README':>9}  flags")
db = storage.connect()
totals = Counter()
for repo in repos:
    history, pieces = pipeline.analyse(db, repo)
    versions = [e for e in history.events if e.change != "removed"]
    merged = sum(e.via_merge for e in versions)
    renamed = sum("renamed" in e.change for e in versions)
    flags = "; ".join(f"{k} ({len(v)} commits)" for k, v in history.flags.items())
    print(f"{repo.name:<42} {history.commits:>7} {len(versions):>8} {merged:>9} "
          f"{renamed:>7} {history.absent_commits:>9}  {flags}")
    totals.update(pieces)
    totals.update(commits=history.commits, versions=len(versions), merged=merged,
                  renamed=renamed, absent=history.absent_commits,
                  flagged=sum(len(v) for v in history.flags.values()))
db.close()

print(f"\nTotal: {totals['commits']} first-parent commits; {totals['versions']} README "
      f"versions, {totals['merged']} of them through merge commits; "
      f"{totals['renamed']} renames; {totals['absent']} commits without a Markdown "
      f"root README; {totals['flagged']} flagged commits")
print(f"README pieces: {totals['code block']} code blocks, {totals['command']} commands, "
      f"{totals['inline code']} inline code, {totals['link']} links")
kinds = ", ".join(f"kind {k} {totals[f'kind {k}']}" for k in range(1, 8))
print(f"Instructions: {sum(totals[f'kind {k}'] for k in range(1, 8))} ({kinds})")
print(f"Evidence files: found for {totals['with_evidence']} of {totals['internal']} internal instructions")
print(f"Checks: {totals['check valid'] + totals['check invalid'] + totals['check not checkable']} "
      f"(valid {totals['check valid']}, invalid {totals['check invalid']}, "
      f"not checkable {totals['check not checkable']})")
print(f"Drift events: D1 {totals['drift D1']} ({totals['open D1']} still open), "
      f"D2 {totals['drift D2']} ({totals['open D2']} still open), "
      f"D3 {totals['drift D3']} ({totals['open D3']} still open)")
for d in ("D1", "D2", "D3"):
    print(f"Warnings after triage, {d}: {totals[f'kept {d}']} kept; rejected {totals[f'T1 {d}']} "
          f"duplicates (T1), {totals[f'F1 {d}']} built-in names (F1), "
          f"{totals[f'F2 {d}']} generated files (F2), {totals[f'F3 {d}']} historical mentions (F3)")
print("Saved: readme_version, readme_flag, readme_piece, claim, check_result and drift_event tables in "
      "B - Collection/database/study.db")
