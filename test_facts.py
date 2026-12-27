"""Small synthetic examples exercise lookup rules independently of the evaluation key."""

import unittest

from facts import extract_answer
from syllabus import Passage


def lookup(query, *items):
    return extract_answer(query, list(items), query.lower())


class FactTests(unittest.TestCase):
    def test_lab_over_theory(self):
        theory = Passage(
            "a",
            6,
            "Third semester. CS123: Logic. Lecture hours: 3; practical hours: -; credits: 4.",
            "CS123",
            "scheme",
        )
        lab = Passage(
            "b",
            7,
            "Third semester. CS145: Logic Lab. Lecture hours: -; practical hours: 4; credits: 2.",
            "CS145",
            "scheme",
        )
        msg, sources = lookup("How many credits for Logic Lab?", theory, lab)
        self.assertEqual(sources, [lab])
        self.assertIn("2 credits", msg)
        self.assertIsNone(lookup("How many credits for Logic Lab?", theory))

    def test_wrong_unit(self):
        unit = Passage(
            "c", 9, "CS123 Logic. UNIT II: Truth tables.", "CS123", "passage"
        )
        self.assertEqual(lookup("What is taught in Unit IV of Logic?", unit), ("", []))
        self.assertEqual(
            lookup("What is taught in Unit II of Control?", unit), ("", [])
        )
        msg, sources = lookup("Where is the unit on truth tables?", unit)
        self.assertIn("Unit II", msg)
        self.assertEqual(sources, [unit])

    def test_totals_require_complete_range(self):
        a = Passage("a", 4, "Third semester scheme total: 18 credits.", "", "total")
        b = Passage("b", 5, "Fourth semester scheme total: 21 credits.", "", "total")
        query = "Total credits for semesters 3 to 4?"
        self.assertIsNone(lookup(query, a))
        msg, sources = lookup(query, b, a)
        self.assertIn("39 credits", msg)
        self.assertEqual(sources, [a, b])

    def test_conflicting_headers(self):
        table = Passage(
            "a",
            4,
            "Third semester. CS123: Logic. Lecture hours: 3; practical hours: 4; credits: 5.",
            "CS123",
            "scheme",
        )
        header = Passage(
            "b",
            6,
            "Paper code: CS125 L T/P Credits Subject: Logic 3 2 5",
            "CS125",
            "passage",
        )
        msg, sources = lookup("Compare practical hours for CS125", header, table)
        self.assertIn("disagree", msg)
        self.assertEqual(sources, [table, header])
