"""Tests of score_readu.py on constructed READU results (rule section 8).

Usage:
    python3 test_score_readu.py
"""
import json
import tempfile
import unittest
from pathlib import Path

import score_readu as s

ITEM = dict(readme="README.md", line=40, text="`npm run build`")


def write(folder, payload):
    run = folder / "2026_12_19T00_00_00" / "study__x__abc"
    run.mkdir(parents=True)
    (run / "pipeline.json").write_text(json.dumps(payload))


def completed(alerts, bug=True, failure=None):
    return {"status": "completed", "judge": {"out_data": {"has_readme_bug": bug, "alerts": alerts,
                                                          "failure_category": failure}}}


class Match(unittest.TestCase):
    def test_location_on_line(self):
        self.assertEqual(s.match({"location": [["README.md", [40]]], "description": "x"}, ITEM), "L")

    def test_location_one_line_away(self):
        self.assertEqual(s.match({"location": [["./README.md", [41]]], "description": "x"}, ITEM), "L")

    def test_location_two_lines_away(self):
        self.assertIsNone(s.match({"location": [["README.md", [42]]], "description": "x"}, ITEM))

    def test_text_match(self):
        a = {"location": [["src/a.js", [3]]], "description": "The command npm run build no longer exists."}
        self.assertEqual(s.match(a, ITEM), "T")

    def test_both(self):
        a = {"location": [["README.md", [39]]], "description": "npm run build was removed"}
        self.assertEqual(s.match(a, ITEM), "L+T")

    def test_short_text_ignored(self):
        item = dict(ITEM, text="`id`")
        self.assertIsNone(s.match({"location": [], "description": "the id field"}, item))

    def test_text_case_sensitive(self):
        self.assertIsNone(s.match({"location": [], "description": "NPM RUN BUILD"}, ITEM))

    def test_other_document(self):
        self.assertIsNone(s.match({"location": [["docs/README.md", [40]]], "description": "x"}, ITEM))


class Results(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_missing_run_is_failure(self):
        self.assertEqual(s.commit_result(self.tmp / "none"), ("READU failure", []))

    def test_filtered_out(self):
        write(self.tmp, {"status": "filtered_out", "judge": None})
        self.assertEqual(s.commit_result(self.tmp), ("ok", []))

    def test_no_readme_bug(self):
        write(self.tmp, completed([{"location": [["README.md", [40]]], "description": "x"}], bug=False))
        self.assertEqual(s.commit_result(self.tmp), ("ok", []))

    def test_alerts(self):
        a = [{"location": [["README.md", [40]]], "description": "x"}]
        write(self.tmp, completed(a))
        self.assertEqual(s.commit_result(self.tmp), ("ok", a))

    def test_judge_failure(self):
        write(self.tmp, completed([], bug=None, failure="llm_error"))
        self.assertEqual(s.commit_result(self.tmp)[0], "READU failure")

    def test_unknown_status_is_failure(self):
        write(self.tmp, {"status": None})
        self.assertEqual(s.commit_result(self.tmp)[0], "READU failure")


class Weighted(unittest.TestCase):
    def test_weighted_precision(self):
        pool = {g: 10 for g in s.GROUPS}
        items = [dict(group=g, drift=(g == "both"), readu=(g in ("both", "neither")), astray=False)
                 for g in s.GROUPS]
        w = s.weighted(items, pool, "readu")
        self.assertAlmostEqual(w["precision"], 0.5)
        self.assertAlmostEqual(w["recall"], 1.0)

    def test_mcnemar(self):
        self.assertAlmostEqual(s.mcnemar_exact(0, 6), 0.03125)


if __name__ == "__main__":
    unittest.main()
