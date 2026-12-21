"""External links, requested twice one week apart (external decay).

Links checked
    Web links (http, https) in the latest README version of each repository,
    taken from the pieces of step 2. Excluded: images and badges, and links to
    the repository's own GitHub pages (these point inside the repository and
    are internal links).

Requests
    HEAD request first; if the server refuses HEAD or the request fails, a GET
    request without downloading the body. Redirects are followed; time-out of
    15 seconds; at least one second between two requests to the same host; a
    neutral user agent without personal details. Each distinct address is
    requested once per round.

Outcome of one request
    ok             HTTP 200-299 after redirects
    undetermined   HTTP 401, 403, 407, 429 or 451 (login required or automated
                   access blocked); never counted as decay
    failed         any other HTTP 400-599 status, or no response (unknown host,
                   refused connection, time-out, certificate error)

External decay
    A link that failed in both rounds. Round 2 runs at least seven days after
    round 1. External decay is reported separately from code drift.
"""
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests

from .storage import connect

USER_AGENT = "readme-link-check/0.1 (academic research)"
TIMEOUT = 15
HOST_DELAY = 1.0
MIN_DAYS_BETWEEN_ROUNDS = 7
UNDETERMINED = {401, 403, 407, 429, 451}


def collect_links(db, repo):
    """Distinct external link targets in the latest README version."""
    row = db.execute("SELECT blob FROM readme_version WHERE repo_id = ? AND blob IS NOT NULL "
                     "ORDER BY position DESC LIMIT 1", (repo.repo_id,)).fetchone()
    if not row:
        return []
    own = f"https://github.com/{repo.name}".lower()
    targets = db.execute("SELECT DISTINCT target FROM readme_piece WHERE repo_id = ? AND blob = ? "
                         "AND kind = 'link' AND is_image = 0 AND "
                         "(target LIKE 'http://%' OR target LIKE 'https://%')",
                         (repo.repo_id, row[0])).fetchall()
    links = []
    for (url,) in targets:
        low = url.lower().rstrip("/")
        if low == own or low.startswith(own + "/") or low.startswith(own + "#"):
            continue
        links.append(url)
    return links


def outcome_of(status):
    if status is None:
        return "failed"
    if 200 <= status < 300:
        return "ok"
    if status in UNDETERMINED:
        return "undetermined"
    return "failed"


class Requester:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.last_request = {}

    def _wait(self, url):
        host = urlsplit(url).hostname or ""
        pause = HOST_DELAY - (time.monotonic() - self.last_request.get(host, 0))
        if pause > 0:
            time.sleep(pause)
        self.last_request[host] = time.monotonic()

    def request(self, url):
        """(method, HTTP status or None, final URL, error message)."""
        head = None
        self._wait(url)
        try:
            r = self.session.head(url, allow_redirects=True, timeout=TIMEOUT)
            if 200 <= r.status_code < 300:
                return "HEAD", r.status_code, r.url, ""
            head = ("HEAD", r.status_code, r.url, "")   # some servers answer HEAD wrongly
        except requests.RequestException:
            pass
        self._wait(url)
        try:
            r = self.session.get(url, allow_redirects=True, timeout=TIMEOUT, stream=True)
            r.close()
            return "GET", r.status_code, r.url, ""
        except requests.RequestException as exc:
            return head or ("GET", None, url, type(exc).__name__)


def run_round(repos, round_no, db=None):
    """Request every external link once; returns a summary per outcome."""
    db = db or connect()
    if round_no == 2:
        first = db.execute("SELECT MIN(requested_at) FROM link_request WHERE round = 1").fetchone()[0]
        if not first:
            raise SystemExit("Round 1 has not been run.")
        days = (datetime.now(timezone.utc) - datetime.fromisoformat(first)).total_seconds() / 86400
        if days < MIN_DAYS_BETWEEN_ROUNDS:
            raise SystemExit(f"Round 2 can run {MIN_DAYS_BETWEEN_ROUNDS} days after round 1 "
                             f"({days:.1f} days so far).")
    requester, answers, summary = Requester(), {}, {}
    for repo in repos:
        db.execute("DELETE FROM link_request WHERE repo_id = ? AND round = ?", (repo.repo_id, round_no))
        for url in collect_links(db, repo):
            if url not in answers:
                answers[url] = (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                *requester.request(url))
            when, method, status, final, error = answers[url]
            outcome = outcome_of(status)
            db.execute("INSERT INTO link_request VALUES (?,?,?,?,?,?,?,?,?)",
                       (repo.repo_id, url, round_no, when, method, status, final, outcome, error))
            summary[outcome] = summary.get(outcome, 0) + 1
        db.commit()
    return summary


def external_decay(db):
    """Links that failed in both rounds: (repository id, URL)."""
    return db.execute("SELECT a.repo_id, a.url FROM link_request a JOIN link_request b "
                      "ON a.repo_id = b.repo_id AND a.url = b.url AND b.round = 2 "
                      "WHERE a.round = 1 AND a.outcome = 'failed' AND b.outcome = 'failed'").fetchall()
