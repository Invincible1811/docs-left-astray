"""The nine components run in order on one repository.

Used by detect.py (the sampled repositories in the study database) and by
check_repo.py (any Git repository), so that both apply exactly the same rules.
"""
from collections import Counter

import git

from . import claims, drift, evidence, filters, parser as readme_parser, readme_history, replay, repository, storage


def analyse(db, repo):
    """Run README history, parser, claims, evidence, replay, drift and filters on one
    repository and store the results in db. Returns (history, counts)."""
    history = readme_history.build(repo)
    storage.save_readme_history(db, repo, history)
    clone = git.Repo(repo.folder)
    counts = Counter()
    for blob in dict.fromkeys(e.blob for e in history.events if e.blob):
        text = repository.readme_text(clone.git.cat_file("-p", blob, stdout_as_string=False))
        found = readme_parser.parse(text)
        storage.save_readme_pieces(db, repo, blob, found)
        counts.update(p.kind for p in found)
    db.commit()
    found_claims = claims.build_claims(db, repo)
    storage.save_claims(db, repo, found_claims)
    proofs = {fp: evidence.find_evidence(repo, c) for fp, c in found_claims.items()}
    storage.save_evidence(db, repo, proofs)
    counts.update(with_evidence=sum(p is not None for p in proofs.values()),
                  internal=sum(c["scope"] == "internal" for c in found_claims.values()))
    results = replay.replay(db, repo)
    storage.save_checks(db, repo, results)
    counts.update(f"check {r[2]}" for r in results)
    events = drift.drift_events(db, repo)
    storage.save_drift(db, repo, events)
    for e in events:
        counts[f"drift {e[1]}"] += 1
        counts[f"open {e[1]}"] += e[4]
    kept = filters.apply(db, repo)
    detector_of = dict(db.execute("SELECT d.event_id, d.detector FROM drift_event d JOIN claim c "
                                  "USING (claim_id) WHERE c.repo_id = ?", (repo.repo_id,)))
    for event_id, reason in kept.items():
        counts[f"{'kept' if reason == 'kept' else reason[:2]} {detector_of[event_id]}"] += 1
    counts.update(f"kind {c['claim_type']}" for c in found_claims.values())
    return history, counts
