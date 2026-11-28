import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import random
import re
import time
import unittest
from dataclasses import asdict

from sentence_evidence import METHOD, main, SentenceCitation, SentenceIndex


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
        self.assertEqual(texts("First paragraph\u2029Second paragraph"),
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

    def test_heading_then_paragraph_separator(self):
        self.assertEqual(texts("# Title\u2029First sentence. Second sentence."),
                         ["# Title", "First sentence.", "Second sentence."])

    def test_heading_after_paragraph_separator(self):
        self.assertEqual(texts("Intro.\u2029# Title\nBody text."),
                         ["Intro.", "# Title", "Body text."])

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


class CoverageTests(unittest.TestCase):
    """Extra coverage added after the fixes; these passed on first run."""

    def setUp(self):
        self.index = SentenceIndex("src", "One. Two. Three.")

    def cit(self, ids, **kw):
        base = dict(source_id="src", content_hash=self.index.content_hash,
                    sentence_ids=ids)
        base.update(kw)
        return SentenceCitation(**base)

    def test_foreign_source_id_rejected(self):
        with self.assertRaises(ValueError):
            self.index.resolve(self.cit(("s1",), source_id="other"))

    def test_foreign_hash_rejected(self):
        with self.assertRaises(ValueError):
            self.index.resolve(self.cit(("s1",), content_hash="0" * 64))

    def test_reordered_ids_rejected(self):
        with self.assertRaises(ValueError):
            self.index.resolve(self.cit(("s2", "s1")))

    def test_repeated_ids_rejected(self):
        with self.assertRaises(ValueError):
            self.index.resolve(self.cit(("s1", "s1")))

    def test_unknown_id_rejected(self):
        with self.assertRaises(ValueError):
            self.index.resolve(self.cit(("s9",)))

    def test_empty_tuple_rejected(self):
        with self.assertRaises(ValueError):
            self.index.resolve(self.cit(()))

    def test_non_citation_rejected(self):
        with self.assertRaises(ValueError):
            self.index.resolve("s1")

    def test_nonadjacent_ids_stay_separate(self):
        spans = self.index.resolve(self.cit(("s1", "s3")))
        self.assertEqual([s.text for s in spans], ["One.", "Three."])

    def test_size_limit_rejects_and_creates_nothing(self):
        with self.assertRaises(ValueError):
            SentenceIndex("src", "x" * 11, max_characters=10)
        self.assertEqual(len(SentenceIndex("src", "x" * 10, max_characters=10).sentences), 1)

    def test_empty_inputs_rejected(self):
        for source_id, content in [("", "x"), ("a", "   "), ("a", "")]:
            with self.subTest(source_id=source_id, content=content):
                with self.assertRaises(ValueError):
                    SentenceIndex(source_id, content)

    def test_fuzz_spans_match_source_slices(self):
        rng = random.Random(20260101)
        pieces = ["word", "Dr", "Fig", "No", "e.g", "3.14", ".", "!", "?", "...", "\"",
                  "\n", "\r", "\r\n", "\u2029", " ", "  ", "\t", "# ", "- ", "1. ",
                  "é", "日本語", "😀", " ", " "]
        for _ in range(300):
            content = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 60)))
            if not content.strip():
                continue
            index = SentenceIndex("fuzz", content)
            previous_end = 0
            for n, span in enumerate(index.sentences, 1):
                self.assertEqual(span.sentence_id, f"s{n}")
                self.assertEqual(span.text, content[span.start:span.end], repr(content))
                self.assertTrue(span.text and not span.text[0].isspace()
                                and not span.text[-1].isspace())
                self.assertGreaterEqual(span.start, previous_end)
                previous_end = span.end
            if index.sentences:
                ids = tuple(s.sentence_id for s in index.sentences)
                self.assertEqual(len(index.resolve(index.cite(ids))), len(ids))


def run_main(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv)
    return code, out.getvalue()


class CliTests(unittest.TestCase):
    def test_demo(self):
        code, out = run_main([])
        self.assertEqual(code, 0)
        self.assertIn("s2\t", out)
        self.assertIn(METHOD, out)
        self.assertIn("Resolved", out)

    def test_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "paper.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Dr. Lee 日本 ran it. It worked.")
            code, out = run_main([path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "s1\tDr. Lee 日本 ran it.\ns2\tIt worked.\n")

    def test_missing_file(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = main(["/nonexistent/nope.txt"])
        self.assertNotEqual(code, 0)
        self.assertIn("nope.txt", err.getvalue())

    def test_python_dash_m(self):
        here = os.path.dirname(os.path.abspath(__file__))
        for args in (["-m", "sentence_evidence"], ["sentence_evidence.py"]):
            result = subprocess.run([sys.executable, *args], cwd=here,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("s2\t", result.stdout)


class ReadmeTests(unittest.TestCase):
    def test_quick_start_example_runs(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        blocks = re.findall(r"```python\n(.*?)```", readme, re.S)
        self.assertTrue(blocks, "README has no python code block")
        old_cwd, old_path = os.getcwd(), list(sys.path)
        out = io.StringIO()
        try:
            with tempfile.TemporaryDirectory() as d:
                os.chdir(d)
                sys.path.insert(0, here)
                with contextlib.redirect_stdout(out):
                    exec(compile(blocks[0], "README.md", "exec"), {"__name__": "readme"})
        finally:
            os.chdir(old_cwd)
            sys.path[:] = old_path
        self.assertIn("rejected: source text has changed", out.getvalue())
        self.assertIn("hash mismatch", out.getvalue())


class Round2Tests(unittest.TestCase):
    def write(self, data, name="paper.txt"):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    # from_file
    def test_from_file_preserves_crlf_and_default_id(self):
        path = self.write(b"One.\r\n\r\nTwo.\r\n")
        index = SentenceIndex.from_file(path)
        self.assertEqual(index.source_id, "paper.txt")
        self.assertIn("\r\n", index.content)
        again = SentenceIndex.from_file(path)
        self.assertEqual(index.content_hash, again.content_hash)
        self.assertEqual(again.resolve(index.cite(("s2",)))[0].text, "Two.")

    def test_from_file_source_id_and_limit(self):
        path = self.write(b"Hello there.")
        self.assertEqual(SentenceIndex.from_file(path, source_id="mine").source_id, "mine")
        with self.assertRaises(ValueError):
            SentenceIndex.from_file(path, max_characters=3)

    def test_from_file_bad_utf8_mentions_utf8(self):
        path = self.write(b"caf\xe9 is good.")
        with self.assertRaisesRegex(ValueError, "UTF-8"):
            SentenceIndex.from_file(path)

    # cite accepts a list
    def test_cite_accepts_list(self):
        index = SentenceIndex("x", "One. Two.")
        self.assertEqual(index.cite(["s1", "s2"]).sentence_ids, ("s1", "s2"))

    # type errors
    def test_wrong_types_raise_type_error(self):
        for source_id, content in [("x", None), (None, "text."), (5, "text."),
                                   ("x", b"bytes.")]:
            with self.subTest(source_id=source_id, content=content):
                with self.assertRaises(TypeError):
                    SentenceIndex(source_id, content)

    # et al.
    def test_et_al_followed_by_paren_or_lowercase_or_digit(self):
        for text in ["Jones et al. (2021) reported it.", "Jones et al. [3] reported it.",
                     "Jones et al. reported it.", "Jones et al. 2021 reported it."]:
            with self.subTest(text=text):
                self.assertEqual(texts(text), [text])

    def test_et_al_before_capital_splits(self):
        self.assertEqual(texts("by Smith et al. We then left."),
                         ["by Smith et al.", "We then left."])

    def test_al_without_et_splits(self):
        self.assertEqual(texts("It is Al. then more."), ["It is Al.", "then more."])
        self.assertEqual(texts("the total al. (x) done."), ["the total al.", "(x) done."])

    # messages
    def test_message_foreign_source(self):
        a = SentenceIndex("A", "One. Two.")
        b = SentenceIndex("B", "One. Two.")
        with self.assertRaisesRegex(ValueError, "citation is for source 'A' but this index is 'B'"):
            b.resolve(a.cite(("s1",)))

    def test_message_hash_mismatch(self):
        a = SentenceIndex("A", "One. Two.")
        b = SentenceIndex("A", "One. Three.")
        with self.assertRaisesRegex(ValueError, r"source text has changed since this "
                                    r"citation was made \(hash mismatch\); re-index and cite again"):
            b.resolve(a.cite(("s1",)))

    def test_message_unknown_id(self):
        index = SentenceIndex("A", "One. Two. Three. Four.")
        with self.assertRaisesRegex(ValueError, "unknown sentence id 's9' "
                                    r"\(this index has s1.s4\)"):
            index.cite(("s9",))

    # CLI
    def test_help_exits_zero_with_both_forms(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
            main(["--help"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("FILE", out.getvalue())
        self.assertIn("demo", out.getvalue())

    def test_cli_too_many_args_exit_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            main(["a", "b"])
        self.assertEqual(cm.exception.code, 2)

    def test_cli_crlf_file_exact(self):
        path = self.write(b"One.\r\n\r\nTwo.\r\n")
        code, out = run_main([path])
        self.assertEqual(out, "s1\tOne.\ns2\tTwo.\n")

    def test_cli_bad_utf8(self):
        path = self.write(b"\xff\xfe bad")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = main([path])
        self.assertEqual(code, 1)
        self.assertIn("UTF-8", err.getvalue())
