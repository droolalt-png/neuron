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


def texts(content):
    return [s.text for s in SentenceIndex("t", content).sentences]


class ParagraphBreakTests(unittest.TestCase):
    def test_lf_blank_line(self):
        self.assertEqual(texts("First\n\nSecond"), ["First", "Second"])

    def test_crlf_blank_line(self):
        self.assertEqual(texts("First\r\n\r\nSecond"), ["First", "Second"])

    def test_cr_blank_line(self):
        self.assertEqual(texts("First\r\rSecond"), ["First", "Second"])

    def test_blank_line_with_horizontal_whitespace(self):
        self.assertEqual(texts("First\n \t\nSecond"), ["First", "Second"])

    def test_paragraph_separator(self):
        self.assertEqual(texts("First paragraph Second paragraph"),
                         ["First paragraph", "Second paragraph"])

    def test_single_line_break_does_not_split(self):
        self.assertEqual(texts("one\ntwo"), ["one\ntwo"])

    def test_single_crlf_does_not_split(self):
        self.assertEqual(texts("one\r\ntwo"), ["one\r\ntwo"])
