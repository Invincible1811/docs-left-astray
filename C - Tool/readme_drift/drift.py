"""Drift events under the commit-attribution rule.

Start of a drift event at commit c (detector D1)
    1. the instruction is valid at c-1 (its last check before c) and invalid at c;
    2. its README line is unchanged: the instruction (same fingerprint, hence the
       same text) is in the README at both c-1 and c;
    3. c modified its evidence file (check trigger "evidence" or "both"); a
       change found only by the pickaxe (trigger "code" or "readme and code")
       re-checks the instruction but does not attribute the drift.
End of the event: the first later commit at which
    - the instruction is valid again                  (fix_kind "claim valid again");
    - its README line is replaced by another instruction of the same kind in the
      same section                                     (fix_kind "readme edited");
    - its README line is removed                       (fix_kind "readme line removed").
An event still open at the snapshot commit (HEAD) is censored. Durations are
measured from the breaking commit to the fixing commit, or to HEAD if censored:
days from committer dates, commits as first-parent positions.

Detectors recorded for the ablations
    D1  the full rule above
    D2  no commit attribution: every stretch in which the instruction is invalid
        is an event, including instructions that were wrong when written (the
        behaviour of a checker without history)
    D3  D1 restricted to code names (kind 3), the scope of DOCER
Not checkable results leave the last valid or invalid status unchanged.
"""
import json
from datetime import datetime

VALID, INVALID = "valid", "invalid"


def _days(start, end):
    return round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() / 86400, 3)


def events_for_claim(claim, checks, head_position, edited_at):
    """Drift events of one claim.

    claim: dict with claim_type and presence ([start, end, line, path] spans);
    checks: [(position, status, trigger)] in position order;
    edited_at: set of positions at which another claim of the same kind and section
               first appears (the README line was edited there).
    Returns [(detector, break_position, fix_position or None, fix_kind or None)]."""
    spans = claim["presence"]
    span_of = {}
    for i, (start, end, _, _) in enumerate(spans):
        span_of[start] = i
    present_before = set()                         # span starts continuing the previous span
    for i in range(1, len(spans)):
        if spans[i][0] == spans[i - 1][1] + 1:
            present_before.add(spans[i][0])

    # where the claim leaves the README: the position after a span not followed directly
    leaves = [end + 1 for i, (start, end, _, _) in enumerate(spans)
              if end < head_position and (i + 1 == len(spans) or spans[i + 1][0] != end + 1)]

    events = []
    for detector in ("D1", "D2"):
        last_status, open_event = None, None
        for position, status, trigger in checks:
            if position in span_of and position not in present_before:
                last_status = None                 # newly written: no status at c-1
            # an open event ends when the claim left the README before this check
            if open_event is not None:
                gone = [p for p in leaves if open_event[0] < p <= position]
                if gone:
                    kind = "readme edited" if gone[0] in edited_at else "readme line removed"
                    events.append((detector, open_event[0], gone[0], kind))
                    open_event = None
            if status not in (VALID, INVALID):
                continue
            if open_event is None and status == INVALID:
                attributed = last_status == VALID and trigger in ("evidence", "both")
                if detector == "D2" or attributed:
                    open_event = (position,)
            elif open_event is not None and status == VALID:
                events.append((detector, open_event[0], position, "claim valid again"))
                open_event = None
            last_status = status
        if open_event is not None:
            gone = [p for p in leaves if p > open_event[0]]
            if gone:
                kind = "readme edited" if gone[0] in edited_at else "readme line removed"
                events.append((detector, open_event[0], gone[0], kind))
            else:
                events.append((detector, open_event[0], None, None))
    if claim["claim_type"] == 3:
        events += [("D3",) + e[1:] for e in events if e[0] == "D1"]
    return events


def drift_events(db, repo):
    """Drift events of every internal claim of a repository, ready to store:
    [(fingerprint, detector, breaking commit, fixing commit, censored, fix_kind,
      days_open, commits_open)]."""
    commits = db.execute("SELECT position, sha, committed_at FROM commit_info WHERE repo_id = ? "
                         "ORDER BY position", (repo.repo_id,)).fetchall()
    sha = {p: s for p, s, _ in commits}
    date = {p: d for p, _, d in commits}
    position_of = {s: p for p, s, _ in commits}
    head = commits[-1][0]
    claims = db.execute("SELECT claim_id, fingerprint, claim_type, readme_section, presence "
                        "FROM claim WHERE repo_id = ? AND scope = 'internal'", (repo.repo_id,)).fetchall()
    first_seen = {}                                # (kind, section) -> positions where a claim first appears
    for _, _, kind, section, presence in claims:
        spans = json.loads(presence)
        for i, span in enumerate(spans):
            if i == 0 or spans[i - 1][1] + 1 != span[0]:
                first_seen.setdefault((kind, section), set()).add(span[0])
    checks = {}
    for claim_id, commit, status, trigger in db.execute(
            "SELECT cr.claim_id, cr.commit_sha, cr.status, cr.trigger FROM check_result cr "
            "JOIN claim c USING (claim_id) WHERE c.repo_id = ?", (repo.repo_id,)):
        checks.setdefault(claim_id, []).append((position_of[commit], status, trigger))
    out = []
    for claim_id, fp, kind, section, presence in claims:
        claim = {"claim_type": kind, "presence": json.loads(presence)}
        timeline = sorted(checks.get(claim_id, []))
        for detector, start, end, fix_kind in events_for_claim(
                claim, timeline, head, first_seen.get((kind, section), set())):
            stop = end if end is not None else head
            out.append((fp, detector, sha[start], sha[end] if end else None, int(end is None),
                        fix_kind, _days(date[start], date[stop]), stop - start))
    return out
