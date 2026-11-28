import unittest

from sentence_evidence import SentenceIndex


class CitationTests(unittest.TestCase):
    def setUp(self):
        self.source = SentenceIndex("sample", "The pot is blue. The soil is dry.")
        self.citation = self.source.cite(("s2",))

    def test_retrieve_passage(self):
        passage, = self.source.resolve(self.citation)
        self.assertEqual(passage.text, "The soil is dry.")

    def test_reject_changed_source(self):
        revised = SentenceIndex("sample", "The pot is blue. The soil is damp.")
        with self.assertRaises(ValueError):
            revised.resolve(self.citation)
