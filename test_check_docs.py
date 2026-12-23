import unittest

from check_docs import check_facts, check_style, find_counts, find_ranges, overlaps, same_range


class RangeTests(unittest.TestCase):
    def test_month_year_range(self):
        (start, end, _), = find_ranges("May 2022 to December 2026")
        self.assertEqual((start, end), ((2022, 5), (2026, 12)))

    def test_year_only_and_dash(self):
        (start, end, _), = find_ranges("2022 – 2026")
        self.assertEqual((start, end), ((2022, None), (2026, None)))

    def test_same_year_range(self):
        (start, end, _), = find_ranges("July to September 2022")
        self.assertEqual((start, end), ((2022, 7), (2022, 9)))

    def test_present(self):
        (_, end, _), = find_ranges("Jan 2020 - present")
        self.assertEqual(end[0], 9999)

    def test_missing_month_is_compatible(self):
        a, = find_ranges("2022 - 2026")
        b, = find_ranges("May 2022 to December 2026")
        c, = find_ranges("May 2022 to November 2026")
        self.assertTrue(same_range(a, b))
        self.assertFalse(same_range(b, c))

    def test_overlap(self):
        a, = find_ranges("May 2022 to December 2026")
        b, = find_ranges("July to September 2022")
        c, = find_ranges("2019 - 2021")
        self.assertTrue(overlaps(a, b))
        self.assertFalse(overlaps(a, c))


class CountTests(unittest.TestCase):
    def test_digits_words_and_adjectives(self):
        self.assertEqual(find_counts("more than 450 lesson sets", "lesson sets"), {450})
        self.assertEqual(find_counts("450+ lesson sets", "lesson sets"), {450})
        self.assertEqual(find_counts("across six senior textbooks", "textbooks"), {6})
        self.assertEqual(find_counts("1,200 lesson sets", "lesson sets"), {1200})

    def test_end_of_a_range_is_not_a_count(self):
        self.assertEqual(find_counts("for Years 7 to 10 textbooks", "textbooks"), set())


class FactTests(unittest.TestCase):
    CONFIG = {"date_anchors": ["Acme", "Intern"], "counts": ["reports"],
              "banned_phrases": [{"phrase": "led the team"}], "pick_one": [["QA Analyst", "Quality Analyst"]]}

    def test_agreeing_documents_pass(self):
        texts = {"a": "Acme, May 2020 to June 2023. Wrote 40 reports. x@example.com",
                 "b": "Acme\n2020 - 2023\nWrote 40 reports. x@example.com"}
        self.assertEqual(check_facts(texts, self.CONFIG), ([], []))

    def test_conflicts_are_found(self):
        texts = {"a": "QA Analyst at Acme, May 2020 to June 2023. Wrote 40 reports. x@example.com",
                 "b": "Quality Analyst at Acme, May 2020 to July 2023. Wrote 45 reports and led the team. y@example.com"}
        problems, notes = check_facts(texts, self.CONFIG)
        joined = " | ".join(problems)
        for expected in ('Dates for "Acme"', 'numbers of "reports"', "More than one email", "led the team"):
            self.assertIn(expected, joined)
        self.assertTrue(any("Mixed wording" in n for n in notes))

    def test_overlap_is_a_note_not_a_conflict(self):
        texts = {"a": "Acme, May 2020 to June 2023\nIntern at Beta, July to August 2020"}
        problems, notes = check_facts(texts, self.CONFIG)
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)


class StyleTests(unittest.TestCase):
    def test_flags(self):
        labels = [h[0] for h in check_style("We leverage robust tools — fast.\nMoreover, it is important to note this.")]
        self.assertEqual(labels.count("AI vocabulary"), 2)
        for label in ("em dash", "stock transition", "filler phrase"):
            self.assertIn(label, labels)

    def test_plain_text_is_clean(self):
        self.assertEqual(check_style("I checked 450 lesson sets and fixed the errors I found."), [])


if __name__ == "__main__":
    unittest.main()
