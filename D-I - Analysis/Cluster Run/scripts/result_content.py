"""The results of one repository in a form that can be compared between databases."""
BY_REPO = ["readme_version", "readme_flag", "readme_piece"]


def columns(db, table, without=()):
    return [r[1] for r in db.execute(f"PRAGMA table_info({table})") if r[1] not in without]


def content(db, repo_id):
    """Every result of one repository, with claims and events identified by content, not number."""
    out = {t: sorted(db.execute(f"SELECT {','.join(columns(db, t))} FROM {t} WHERE repo_id = ?", (repo_id,)), key=repr)
           for t in BY_REPO}
    claim = columns(db, "claim", ("claim_id",))
    out["claim"] = sorted(db.execute(f"SELECT {','.join(claim)} FROM claim WHERE repo_id = ?", (repo_id,)), key=repr)
    for table, own in (("check_result", ("claim_id",)), ("drift_event", ("claim_id", "event_id", "triage"))):
        names = ",".join(f"x.{c}" for c in columns(db, table, own))
        extra = ", CASE WHEN x.triage LIKE 'T1%' THEN 'T1' ELSE x.triage END" if table == "drift_event" else ""
        out[table] = sorted(db.execute(f"SELECT c.fingerprint, {names}{extra} FROM {table} x JOIN claim c "
                                       "USING (claim_id) WHERE c.repo_id = ?", (repo_id,)), key=repr)
    return out
