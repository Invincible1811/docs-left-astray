"""Write detector results to the study database (B - Collection/database/study.db).

Tables written by the detector are created if they do not exist, so that the
database built from schema.sql does not need to be rebuilt as components are
added. The definitions here match those in schema.sql.
"""
import json
import sqlite3

from .repository import DATABASE

DETECTOR_TABLES = """
CREATE TABLE IF NOT EXISTS readme_version (
    repo_id        INTEGER NOT NULL REFERENCES repository(repo_id),
    commit_sha     TEXT NOT NULL,
    position       INTEGER NOT NULL,   -- first-parent position of the commit
    committed_at   TEXT NOT NULL,
    change         TEXT NOT NULL CHECK (change IN ('added', 'modified', 'renamed',
                                       'renamed and modified', 'removed')),
    path           TEXT,               -- README path after the commit (NULL if removed)
    old_path       TEXT,
    blob           TEXT,               -- Git blob identifier of the README version
    via_merge      INTEGER NOT NULL CHECK (via_merge IN (0, 1)),
    PRIMARY KEY (repo_id, commit_sha)
);
CREATE TABLE IF NOT EXISTS readme_piece (
    repo_id        INTEGER NOT NULL REFERENCES repository(repo_id),
    blob           TEXT NOT NULL,      -- README version (Git blob identifier)
    piece_no       INTEGER NOT NULL,   -- order in the README version
    kind           TEXT NOT NULL CHECK (kind IN ('code block', 'command',
                                       'inline code', 'link')),
    text           TEXT NOT NULL,
    line_start     INTEGER NOT NULL,
    line_end       INTEGER NOT NULL,
    section        TEXT NOT NULL,      -- heading path
    language       TEXT NOT NULL,      -- code-block info string
    parent         INTEGER,            -- code block a command was taken from
    sentence       TEXT NOT NULL,      -- sentence around inline code or a link
    target         TEXT NOT NULL,      -- link target
    is_image       INTEGER NOT NULL CHECK (is_image IN (0, 1)),
    fingerprint    TEXT NOT NULL,      -- same piece across README versions
    PRIMARY KEY (repo_id, blob, piece_no)
);
CREATE TABLE IF NOT EXISTS link_request (
    repo_id        INTEGER NOT NULL REFERENCES repository(repo_id),
    url            TEXT NOT NULL,      -- link target in the latest README version
    round          INTEGER NOT NULL CHECK (round IN (1, 2)),
    requested_at   TEXT NOT NULL,
    method         TEXT NOT NULL,      -- HEAD or GET
    http_status    INTEGER,            -- NULL if no response
    final_url      TEXT,               -- after redirects
    outcome        TEXT NOT NULL CHECK (outcome IN ('ok', 'failed', 'undetermined')),
    error          TEXT NOT NULL,      -- type of network error, if any
    PRIMARY KEY (repo_id, url, round)
);
CREATE TABLE IF NOT EXISTS readme_flag (
    repo_id        INTEGER NOT NULL REFERENCES repository(repo_id),
    commit_sha     TEXT NOT NULL,
    position       INTEGER NOT NULL,
    flag           TEXT NOT NULL,
    PRIMARY KEY (repo_id, commit_sha, flag)
);
"""


DRIFT_EVENT = """CREATE TABLE drift_event (
    event_id         INTEGER PRIMARY KEY,
    claim_id         INTEGER NOT NULL REFERENCES claim(claim_id),
    detector         TEXT NOT NULL DEFAULT 'D1' CHECK (detector IN ('D1', 'D2', 'D3')),
    breaking_commit  TEXT NOT NULL,       -- passes at c-1, fails at c
    fixing_commit    TEXT,                -- NULL while still open
    censored         INTEGER NOT NULL CHECK (censored IN (0, 1)),  -- 1 = not fixed by HEAD
    fix_kind         TEXT CHECK (fix_kind IN ('readme edited', 'readme line removed', 'claim valid again')),
    days_open        REAL NOT NULL,       -- to fixing commit, or to HEAD if censored
    commits_open     INTEGER NOT NULL,    -- first-parent commits, same rule
    cause            TEXT NOT NULL CHECK (cause IN ('code drift', 'external decay'))
)"""

CLAIM_COLUMNS = {"fingerprint": "TEXT", "piece_kind": "TEXT", "presence": "TEXT"}   # added to the claim table
CHECK_COLUMNS = {"trigger": "TEXT"}   # added to the check_result table
DRIFT_COLUMNS = {"triage": "TEXT"}    # added to the drift_event table


def connect():
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(DETECTOR_TABLES)
    existing = {row[1] for row in db.execute("PRAGMA table_info(claim)")}
    for column, kind in CLAIM_COLUMNS.items():
        if column not in existing:
            db.execute(f"ALTER TABLE claim ADD COLUMN {column} {kind}")
    definition = db.execute("SELECT sql FROM sqlite_master WHERE name = 'drift_event'").fetchone()[0]
    if "readme line removed" not in definition:    # third way a drift ends; table still empty
        if db.execute("SELECT COUNT(*) FROM drift_event").fetchone()[0] == 0:
            db.execute("DROP TABLE drift_event")
            db.execute(DRIFT_EVENT)
            db.execute("CREATE INDEX IF NOT EXISTS idx_drift_claim ON drift_event(claim_id)")
    existing = {row[1] for row in db.execute("PRAGMA table_info(check_result)")}
    for column, kind in CHECK_COLUMNS.items():
        if column not in existing:
            db.execute(f"ALTER TABLE check_result ADD COLUMN {column} {kind}")
    existing = {row[1] for row in db.execute("PRAGMA table_info(drift_event)")}
    for column, kind in DRIFT_COLUMNS.items():
        if column not in existing:
            db.execute(f"ALTER TABLE drift_event ADD COLUMN {column} {kind}")
    return db


def save_readme_history(db, repo, history):
    """Replace the stored README history of one repository."""
    db.execute("DELETE FROM readme_version WHERE repo_id = ?", (repo.repo_id,))
    db.execute("DELETE FROM readme_flag WHERE repo_id = ?", (repo.repo_id,))
    db.executemany(
        "INSERT INTO readme_version VALUES (?,?,?,?,?,?,?,?,?)",
        [(repo.repo_id, e.commit, e.position, e.committed_at, e.change, e.path,
          e.old_path, e.blob, int(e.via_merge)) for e in history.events])
    db.executemany(
        "INSERT INTO readme_flag VALUES (?,?,?,?)",
        [(repo.repo_id, sha, position, flag)
         for flag, hits in history.flags.items() for position, sha in hits])
    db.commit()


def save_readme_pieces(db, repo, blob, pieces):
    """Replace the stored pieces of one README version."""
    db.execute("DELETE FROM readme_piece WHERE repo_id = ? AND blob = ?", (repo.repo_id, blob))
    db.executemany(
        "INSERT INTO readme_piece VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(repo.repo_id, blob, n, p.kind, p.text, p.line_start, p.line_end, p.section,
          p.language, p.parent, p.sentence, p.target, p.is_image, p.fingerprint)
         for n, p in enumerate(pieces, 1)])


def save_claims(db, repo, claims):
    """Replace the stored claims of one repository (and their check results and drift events)."""
    db.execute("DELETE FROM drift_event WHERE claim_id IN "
               "(SELECT claim_id FROM claim WHERE repo_id = ?)", (repo.repo_id,))
    db.execute("DELETE FROM check_result WHERE claim_id IN "
               "(SELECT claim_id FROM claim WHERE repo_id = ?)", (repo.repo_id,))
    db.execute("DELETE FROM claim WHERE repo_id = ?", (repo.repo_id,))
    db.executemany(
        "INSERT INTO claim (repo_id, claim_type, text, readme_path, readme_line, readme_section, "
        "evidence_file, scope, first_seen_commit, last_seen_commit, fingerprint, piece_kind, presence) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(repo.repo_id, c["claim_type"], c["text"], c["readme_path"], c["readme_line"],
          c["readme_section"], c.get("evidence_file"), c["scope"], c["first_seen_commit"],
          c["last_seen_commit"], fp, c["piece_kind"], json.dumps(c["presence"]))
         for fp, c in claims.items()])
    db.commit()


def save_evidence(db, repo, evidence):
    """Store the evidence file of each claim: {fingerprint: path or None}."""
    db.executemany("UPDATE claim SET evidence_file = ? WHERE repo_id = ? AND fingerprint = ?",
                   [(path, repo.repo_id, fp) for fp, path in evidence.items()])
    db.commit()


def save_checks(db, repo, results):
    """Store check results: list of (fingerprint, commit, status, message, line, trigger)."""
    ids = dict(db.execute("SELECT fingerprint, claim_id FROM claim WHERE repo_id = ?", (repo.repo_id,)))
    db.execute("DELETE FROM check_result WHERE claim_id IN (SELECT claim_id FROM claim WHERE repo_id = ?)",
               (repo.repo_id,))
    db.executemany(
        "INSERT INTO check_result (claim_id, commit_sha, status, evidence_message, readme_line, trigger) "
        "VALUES (?,?,?,?,?,?)",
        [(ids[fp], commit, status, message, line, trigger)
         for fp, commit, status, message, line, trigger in results])
    db.commit()


def save_drift(db, repo, events):
    """Replace the drift events (code drift) of one repository."""
    ids = dict(db.execute("SELECT fingerprint, claim_id FROM claim WHERE repo_id = ?", (repo.repo_id,)))
    db.execute("DELETE FROM drift_event WHERE claim_id IN (SELECT claim_id FROM claim WHERE repo_id = ?)",
               (repo.repo_id,))
    db.executemany(
        "INSERT INTO drift_event (claim_id, detector, breaking_commit, fixing_commit, censored, fix_kind, "
        "days_open, commits_open, cause) VALUES (?,?,?,?,?,?,?,?, 'code drift')",
        [(ids[fp], *rest) for fp, *rest in events])
    db.commit()


def write_review(db, repos, path):
    """Labelling sheet of the D1 drift events: one row per kept event, with the number of
    duplicate mentions it stands for (T1) and empty columns for the researchers' labels.
    Rejected events stay in the database (drift_event.triage) and are not listed."""
    import csv
    import re
    kinds = {1: "1 install/build", 2: "2 command-line usage", 3: "3 code name", 4: "4 path",
             5: "5 version", 6: "6 environment variable", 7: "7 link"}
    ids = [r.repo_id for r in repos]
    rows = db.execute(
        f"SELECT d.event_id, r.name, c.claim_type, c.text, c.readme_path, c.readme_section, "
        f"d.breaking_commit, d.fixing_commit, coalesce(d.fix_kind, 'still open'), d.days_open, "
        f"d.commits_open, d.triage, cr.evidence_message "
        f"FROM drift_event d JOIN claim c USING (claim_id) JOIN repository r ON r.repo_id = c.repo_id "
        f"LEFT JOIN check_result cr ON cr.claim_id = d.claim_id AND cr.commit_sha = d.breaking_commit "
        f"WHERE d.detector = 'D1' AND c.repo_id IN ({','.join('?' * len(ids))}) "
        f"ORDER BY r.name, d.event_id", ids).fetchall()
    duplicates = {}
    for row in rows:
        m = re.match(r"T1 duplicate of event (\d+)", row[11] or "")
        if m:
            duplicates[int(m.group(1))] = duplicates.get(int(m.group(1)), 0) + 1
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["no", "event_id", "repository", "kind", "instruction", "readme", "section",
                    "breaking_commit_url", "fixing_commit_url", "how_it_ended", "days_open",
                    "commits_open", "evidence_at_break", "duplicates",
                    "label_researcher_1", "label_researcher_2", "agreed_label", "cause", "notes"])
        no = 0
        for (event_id, name, kind, text, readme, section, broke, fixed, ended, days, commits,
             triage, message) in rows:
            if triage != "kept":
                continue
            no += 1
            url = f"https://github.com/{name}/commit/"
            w.writerow([no, event_id, name, kinds.get(kind, kind), text, readme, section, url + broke,
                        url + fixed if fixed else "", ended, days, commits, message,
                        duplicates.get(event_id, 0), "", "", "", "", ""])
    return path
