import json
import time
import unittest
from dataclasses import asdict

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


class AbbreviationTests(unittest.TestCase):
    def test_dr(self):
        self.assertEqual(texts("Dr. Smith arrived. He sat."),
                         ["Dr. Smith arrived.", "He sat."])

    def test_fig(self):
        self.assertEqual(texts("See Fig. 2 for details. Next."),
                         ["See Fig. 2 for details.", "Next."])

    def test_eg(self):
        self.assertEqual(texts("e.g. this works. Done."),
                         ["e.g. this works.", "Done."])

    def test_capitalized_variants(self):
        self.assertEqual(len(texts("Cf. the table. Vs. the control. Done.")), 3)
        self.assertEqual(len(texts("I.e. this one. Done.")), 2)

    def test_no_before_digit_is_abbreviation(self):
        self.assertEqual(texts("See No. 5 now. Done."), ["See No. 5 now.", "Done."])

    def test_no_as_word_still_splits(self):
        self.assertEqual(texts("The answer is No. Then we left."),
                         ["The answer is No.", "Then we left."])

    def test_whole_word_only(self):
        # "Radio." ends in "io", "Condo." must not be treated as "Do"-like; and
        # a word merely ending in an abbreviation ("Mundr.") is not one.
        self.assertEqual(texts("It was Mundr. Then more."), ["It was Mundr.", "Then more."])
        self.assertEqual(texts("Use Prof. Lee. Then go."), ["Use Prof. Lee.", "Then go."])

    def test_all_listed_abbreviations(self):
        for abbr in ["Dr", "Mr", "Mrs", "Ms", "Prof", "Fig", "Figs", "Eq", "Eqs",
                     "Sec", "cf", "vs", "e.g", "i.e", "Cf", "Vs", "E.g", "I.e"]:
            with self.subTest(abbr=abbr):
                self.assertEqual(len(texts(f"A {abbr}. B end. C.")), 2)

    def test_decimal_kept(self):
        self.assertEqual(texts("Pi is 3.14 roughly. Ok."), ["Pi is 3.14 roughly.", "Ok."])


class MarkdownTests(unittest.TestCase):
    def test_heading_then_body(self):
        self.assertEqual(texts("# Title\nBody text here."), ["# Title", "Body text here."])

    def test_list_items(self):
        self.assertEqual(texts("Intro:\n- one\n- two"), ["Intro:", "- one", "- two"])

    def test_list_marker_variants(self):
        self.assertEqual(texts("a\n* b\n+ c\n1. d\n2) e"),
                         ["a", "* b", "+ c", "1. d", "2) e"])

    def test_heading_after_text(self):
        self.assertEqual(texts("Body.\n## Next\nMore."), ["Body.", "## Next", "More."])

    def test_hyphen_in_prose_is_not_a_list(self):
        self.assertEqual(texts("one\n-two"), ["one\n-two"])

    def test_hash_without_space_is_not_heading(self):
        self.assertEqual(texts("one\n#hashtag"), ["one\n#hashtag"])

    def test_crlf_markdown(self):
        self.assertEqual(texts("# T\r\nBody."), ["# T", "Body."])


class SerializationTests(unittest.TestCase):
    def setUp(self):
        self.index = SentenceIndex("sample", "The pot is blue. The soil is dry. Done.")
        self.citation = self.index.cite(("s1", "s3"))

    def test_to_dict_uses_list(self):
        d = self.citation.to_dict()
        self.assertEqual(d["sentence_ids"], ["s1", "s3"])
        self.assertEqual(set(d), {"source_id", "content_hash", "sentence_ids", "method"})

    def test_json_round_trip_via_from_dict(self):
        loaded = SentenceCitation.from_dict(json.loads(json.dumps(self.citation.to_dict())))
        self.assertEqual(loaded, self.citation)
        self.assertEqual([s.sentence_id for s in self.index.resolve(loaded)], ["s1", "s3"])

    def test_asdict_json_splat_resolves(self):
        loaded = SentenceCitation(**json.loads(json.dumps(asdict(self.citation))))
        self.assertIsInstance(loaded.sentence_ids, tuple)
        self.assertEqual(len(self.index.resolve(loaded)), 2)

    def test_from_dict_rejects_bad_input(self):
        good = self.citation.to_dict()
        bad = [
            "not a dict",
            {k: v for k, v in good.items() if k != "method"},
            {**good, "extra": 1},
            {**good, "sentence_ids": "s1"},
            {**good, "sentence_ids": [1]},
            {**good, "source_id": 5},
            {**good, "content_hash": None},
        ]
        for d in bad:
            with self.subTest(d=d), self.assertRaises(ValueError):
                SentenceCitation.from_dict(d)


class SpeedTests(unittest.TestCase):
    def test_resolve_is_fast_on_large_index(self):
        # Performance coverage; added together with the fix (not failing-first).
        content = " ".join(f"Word{n} here." for n in range(100_000))
        index = SentenceIndex("big", content, max_characters=len(content))
        self.assertEqual(len(index.sentences), 100_000)
        citation = index.cite(("s77",))
        start = time.perf_counter()
        for _ in range(1000):
            index.resolve(citation)
        self.assertLess(time.perf_counter() - start, 2.0)
