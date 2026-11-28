import unittest

from sentence_evidence import METHOD, SentenceCitation, SentenceIndex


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


class MethodVersionTests(unittest.TestCase):
    def test_method_is_v2(self):
        self.assertEqual(METHOD, "sentence-spans-v2")

    def test_v1_citation_rejected_with_clear_error(self):
        index = SentenceIndex("sample", "The pot is blue. The soil is dry.")
        old = SentenceCitation("sample", index.content_hash, ("s1",),
                               method="sentence-spans-v1")
        with self.assertRaisesRegex(ValueError, "method"):
            index.resolve(old)
