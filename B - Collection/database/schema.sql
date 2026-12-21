-- Database schema for the README drift study.
-- Five levels: repository -> claim -> check -> drift event -> evaluation,
-- plus three supporting tables (commit_info, language, link_check).
-- Privacy: author names and e-mail addresses are not stored;
-- commits are identified by their SHA only.
-- Dates are ISO 8601 text with time zone; commit times are COMMITTER dates
-- (when a change reached the default branch).

PRAGMA foreign_keys = ON;

-- Level 1: the sampled project (grouping for RQ1) -----------------------------
CREATE TABLE repository (
    repo_id              INTEGER PRIMARY KEY,   -- GitHub repository id
    name                 TEXT NOT NULL UNIQUE,  -- current owner/name
    name_in_seart        TEXT NOT NULL,         -- name in the SEART export
    sample_set           TEXT NOT NULL CHECK (sample_set IN ('study', 'development')),
    sample_order         INTEGER NOT NULL,      -- 1-200 study, 201-220 development
    shuffle_rank         INTEGER NOT NULL,      -- position in shuffled_frame.csv
    url                  TEXT NOT NULL,
    licence              TEXT NOT NULL,         -- SPDX id, OSI-approved
    language             TEXT NOT NULL CHECK (language IN ('Python', 'JavaScript', 'TypeScript')),
    stars                INTEGER NOT NULL,      -- SEART, 29 Nov 2026
    commits_seart        INTEGER NOT NULL,      -- all commits, as counted by SEART
    commits_all          INTEGER NOT NULL,      -- all commits reachable from HEAD in the clone
    commits_first_parent INTEGER NOT NULL,      -- first-parent commits (the history studied)
    first_commit_date    TEXT NOT NULL,         -- first first-parent commit (committer date)
    last_commit_date     TEXT NOT NULL,         -- HEAD (committer date)
    default_branch       TEXT NOT NULL,
    head_commit          TEXT NOT NULL,         -- latest commit of the cloned snapshot
    cloned_at            TEXT NOT NULL,
    clone_folder         TEXT NOT NULL,         -- folder name under B - Collection/clones
    readme_path          TEXT NOT NULL          -- README GitHub showed on 29 Nov 2026
);

-- Supporting table: every first-parent commit, for "days and commits open" (RQ2)
CREATE TABLE commit_info (
    repo_id        INTEGER NOT NULL REFERENCES repository(repo_id),
    sha            TEXT NOT NULL,
    position       INTEGER NOT NULL,   -- 1 = oldest first-parent commit, n = HEAD
    committed_at   TEXT NOT NULL,      -- committer date
    subject        TEXT,               -- first line of the commit message; @user and
                                       -- merge-source names removed, lines with an
                                       -- e-mail address withheld; used for
                                       -- analysis and labelling only, excluded from
                                       -- the published dataset (commit SHAs only)
    PRIMARY KEY (repo_id, sha),
    UNIQUE (repo_id, position)
);

-- Supporting table: bytes per language from the GitHub REST API
CREATE TABLE language (
    repo_id   INTEGER NOT NULL REFERENCES repository(repo_id),
    language  TEXT NOT NULL,
    bytes     INTEGER NOT NULL,
    share     REAL NOT NULL,
    PRIMARY KEY (repo_id, language)
);

-- Level 2: one checkable statement in a README (unit of analysis) ---------------
CREATE TABLE claim (
    claim_id           INTEGER PRIMARY KEY,
    repo_id            INTEGER NOT NULL REFERENCES repository(repo_id),
    claim_type         INTEGER NOT NULL CHECK (claim_type BETWEEN 1 AND 7),
                       -- 1 install/build, 2 command-line usage, 3 code names,
                       -- 4 paths, 5 versions, 6 environment variables, 7 links
    text               TEXT NOT NULL,     -- excluded from the published dataset, which holds references only
    readme_path        TEXT NOT NULL,
    readme_line        INTEGER,           -- line at first_seen_commit
    readme_section     TEXT,              -- heading the claim sits under
    evidence_file      TEXT,              -- file that makes the claim true (NULL if none)
    scope              TEXT NOT NULL CHECK (scope IN ('internal', 'external')),
    first_seen_commit  TEXT NOT NULL,     -- commit where the claim first appears
    last_seen_commit   TEXT               -- last commit where it is still in the README
);

-- Level 3: validity of a claim at one commit ------------------------------------
CREATE TABLE check_result (
    claim_id          INTEGER NOT NULL REFERENCES claim(claim_id),
    commit_sha        TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('valid', 'invalid', 'not checkable')),
    evidence_message  TEXT,               -- e.g. "option --out not defined in src/cli.py"
    readme_line       INTEGER,            -- line of the claim at this commit
    PRIMARY KEY (claim_id, commit_sha)
);

-- Supporting table: external links, requested twice one week apart
CREATE TABLE link_check (
    claim_id     INTEGER NOT NULL REFERENCES claim(claim_id),
    round        INTEGER NOT NULL CHECK (round IN (1, 2)),
    checked_at   TEXT NOT NULL,
    http_status  INTEGER,                 -- NULL if no answer
    ok           INTEGER NOT NULL CHECK (ok IN (0, 1)),
    PRIMARY KEY (claim_id, round)
);

-- Level 4: one period of drift (RQ1, RQ2) --------------------------------------
CREATE TABLE drift_event (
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
);

-- Level 5a: ground truth for RQ3 (300 blind-labelled claims) -------------------
CREATE TABLE evaluation_label (
    claim_id         INTEGER NOT NULL REFERENCES claim(claim_id),
    commit_sha       TEXT NOT NULL,       -- commit at which the claim was labelled
    selection_group  TEXT NOT NULL CHECK (selection_group IN
                     ('proposed only', 'DOCER only', 'both', 'neither')),
    flagged_proposed INTEGER CHECK (flagged_proposed IN (0, 1)),
    flagged_docer    INTEGER CHECK (flagged_docer IN (0, 1)),
    flagged_readu    INTEGER CHECK (flagged_readu IN (0, 1)),
    label_researcher_1 TEXT CHECK (label_researcher_1 IN ('drift', 'no drift', 'unsure')),
    label_researcher_2 TEXT CHECK (label_researcher_2 IN ('drift', 'no drift', 'unsure')),
    label_agreed     TEXT CHECK (label_agreed IN ('drift', 'no drift')),
    cause_agreed     TEXT,                -- e.g. code change, external cause, environment
    breaking_commit_correct INTEGER CHECK (breaking_commit_correct IN (0, 1)),
    PRIMARY KEY (claim_id, commit_sha)
);

-- Level 5b: repair results for RQ4 ----------------------------------------------
CREATE TABLE evaluation_repair (
    event_id         INTEGER NOT NULL REFERENCES drift_event(event_id),
    prompt_variant   TEXT NOT NULL CHECK (prompt_variant IN ('R1', 'R2')),
    suggested_fix    TEXT,
    developer_fix    TEXT,
    exact_match      INTEGER CHECK (exact_match IN (0, 1)),
    meteor           REAL,
    f1               REAL,
    baseline_meteor  REAL,                -- unchanged outdated line as baseline
    baseline_f1      REAL,
    rating_researcher_1 INTEGER,          -- usefulness rating
    rating_researcher_2 INTEGER,
    PRIMARY KEY (event_id, prompt_variant)
);

CREATE INDEX idx_claim_repo   ON claim(repo_id);
CREATE INDEX idx_check_commit ON check_result(commit_sha);
CREATE INDEX idx_drift_claim  ON drift_event(claim_id);
