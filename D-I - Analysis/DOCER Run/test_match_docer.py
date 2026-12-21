"""Tests match_docer.py on constructed DOCER tables (section 9 of the matching rule).

Run: python test_match_docer.py
"""
import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path

import match_docer

SCHEMA = """
CREATE TABLE repository (repo_id INTEGER PRIMARY KEY, name TEXT, sample_set TEXT);
CREATE TABLE commit_info (repo_id INTEGER, sha TEXT, position INTEGER);
CREATE TABLE claim (claim_id INTEGER PRIMARY KEY, repo_id INTEGER, claim_type INTEGER, piece_kind TEXT,
                    text TEXT, readme_path TEXT, first_seen_commit TEXT, last_seen_commit TEXT);
CREATE TABLE drift_event (event_id INTEGER PRIMARY KEY, claim_id INTEGER, detector TEXT,
                          breaking_commit TEXT, triage TEXT, cause TEXT);
"""
REVS = [f"rev_{i}" for i in range(1, 9)]
# Report rows: element, page type, page name, rev_1 .. rev_8
REPORT = [
    ("foo", "repo", "README.md", ".", "3", "0", "0", "2", "0", "-", "0"),   # drop-rise-drop, '-' breaks a run
    ("requirements.txt", "repo", "README.md", ".", "1", "0", "0", "-", "-", "-", "-"),  # M2 token match
    ("bar", "repo", "README.md", ".", "0", "1", "0", "-", "-", "-", "-"),   # zero before any positive is not a warning
    ("outside", "repo", "README.md", ".", "1", "0", "-", "-", "-", "-", "-"),  # claim only in another README
    ("late", "repo", "README.md", ".", "-", "-", "-", "1", "0", "-", "-"),  # warning after the claim's period
    ("nomatch", "repo", "README.md", ".", "2", "0", "-", "-", "-", "-", "-"),  # no claim at all
    ("foo", "wiki", "Home.md", ".", "1", "0", "-", "-", "-", "-", "-"),     # wiki pages are ignored
]
CLAIMS = [  # id, type, kind, text, path, first, last
    (1, 3, "inline code", "`foo`", "README.md", "c2", "c8"),
    (2, 1, "command", "pip install -r requirements.txt", "README.md", "c2", "c8"),
    (3, 3, "inline code", "outside", "docs/README.md", "c2", "c8"),
    (4, 4, "inline code", "late", "README.md", "c2", "c4"),
    (5, 3, "inline code", "bar", "README.md", "c2", None),
    (6, 3, "inline code", "baz", "README.md", "c2", "c8"),
    (7, 7, "link", "https://example.org", "README.md", "c2", "c8"),
]
EVENTS = [  # id, claim, detector, commit, triage
    (1, 1, "D1", "c3", "kept"), (2, 5, "D1", "c6", "kept"), (3, 5, "D1", "c4", "T1 duplicate of event 2"),
    (4, 6, "D1", "c5", "kept"), (5, 6, "D3", "c5", "kept"),
]


def build(root):
    db = sqlite3.connect(root / "test.db")
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO repository VALUES (?,?,'study')", [(1, "o/done"), (2, "o/running"), (3, "o/empty")])
    db.executemany("INSERT INTO commit_info VALUES (?,?,?)", [(r, f"c{i}", i) for r in (1, 2, 3) for i in range(1, 9)])
    db.executemany("INSERT INTO claim VALUES (?,1,?,?,?,?,?,?)", CLAIMS)
    db.execute("INSERT INTO claim VALUES (8,3,3,'inline code','qux','README.md','c1','c8')")
    db.executemany("INSERT INTO drift_event VALUES (?,?,?,?,?,'code drift')", EVENTS)
    db.commit()
    res = root / "pkg"
    res.mkdir()
    with open(res / "study_list.tsv", "w") as f:
        f.write("o/done\to__done\tc8\no/running\to__running\tc8\no/empty\to__empty\tc8\n")
    done, running, empty = (res / "results" / n for n in ("o__done", "o__running", "o__empty"))
    for d in (done, running, empty):
        d.mkdir(parents=True)
    (done / "run_record.txt").write_text("repository=o/done\nreport=yes\nfinished=x\n")
    (running / "run_record.txt").write_text("repository=o/running\n")
    (empty / "run_record.txt").write_text("repository=o/empty\nreport=none (no README.md)\nfinished=x\n")
    with open(done / "all_revisions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["page_id", "rev_id", "rev_SHA", "rev_timestamp", "doc_SHA", "doc_timestamp"])
        for i in range(2, 9):
            w.writerow([0, i, f"c{i}", 0, "c2", 0])
            w.writerow([1, i, f"c{i}", 0, "w1", 0])
    with open(done / "o_done_all.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code_element", "page_type", "page_name", *REVS, "doc_link", "source_link"])
        for row in REPORT:
            w.writerow([*row, "link", "link"])
    return root / "test.db", res


class MatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        db, res = build(root)
        match_docer.main(str(db), str(res), str(root / "out"))
        read = lambda n: list(csv.DictReader(open(root / "out" / n)))
        cls.claims = {int(r["claim_id"]): r for r in read("claim_verdicts.csv")}
        cls.warnings = read("docer_warnings.csv")
        cls.only = {r["element"]: r for r in read("docer_only_items.csv")}
        cls.status = {r["repository"]: r for r in read("project_status.csv")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_warnings_drop_rise_drop_and_dash(self):
        foo = sorted(int(w["breaking_position"]) for w in self.warnings if w["element"] == "foo")
        self.assertEqual(foo, [3, 6, 8])

    def test_zero_before_positive_is_not_a_warning(self):
        bar = [int(w["breaking_position"]) for w in self.warnings if w["element"] == "bar"]
        self.assertEqual(bar, [4])

    def test_wiki_ignored_and_total(self):
        self.assertEqual(len(self.warnings), 8)

    def test_exact_match_with_backticks_both(self):
        c = self.claims[1]
        self.assertEqual((c["stratum"], c["stratum_m1"], c["commit_agreement"]), ("both", "both", "same commit"))

    def test_token_match_counts_only_in_main_result(self):
        c = self.claims[2]
        self.assertEqual((c["stratum"], c["stratum_m1"]), ("DOCER only", "neither"))

    def test_outside_readme_md(self):
        c = self.claims[3]
        self.assertEqual((c["docer_scope"], c["stratum"]), ("outside DOCER's scope", "neither"))
        self.assertIn("outside", self.only)

    def test_warning_outside_period(self):
        self.assertEqual(self.claims[4]["stratum"], "neither")
        self.assertIn("late", self.only)

    def test_kept_events_only_and_distance(self):
        c = self.claims[5]
        self.assertEqual((c["stratum"], c["commit_distance"]), ("both", "2"))

    def test_proposed_only_and_d3(self):
        c = self.claims[6]
        self.assertEqual((c["stratum"], c["d3_flag"], c["set_B"]), ("proposed only", "1", "1"))

    def test_sets(self):
        self.assertEqual((self.claims[2]["set_A"], self.claims[2]["set_B"]), ("1", "0"))
        self.assertEqual(self.claims[7]["set_A"], "0")

    def test_unmatched_element(self):
        self.assertEqual(set(self.only), {"outside", "late", "nomatch"})

    def test_project_status(self):
        self.assertEqual(self.status["o/running"]["docer_run"], "not finished")
        self.assertNotIn("o/running", {r["repository"] for r in self.claims.values()})
        self.assertEqual(self.claims[8]["stratum"], "neither")   # finished, no report: nothing flagged


if __name__ == "__main__":
    unittest.main(verbosity=2)
