"""Exact, version-bound citation spans; opt-in and independent of model policy.

This is a deterministic sentence-like splitter, not a linguistic parser. Resolving
a citation proves where its text came from, never that it supports a claim.

Method versions: ``sentence-spans-v2`` (current) splits at paragraph breaks in
any line-ending style, keeps common research abbreviations such as "Dr." and
"Fig." intact, and starts new spans at Markdown headings and list items.
``sentence-spans-v1`` did none of this, so the same text got different sentence
IDs. Because IDs would silently point at other text, v1 citations are rejected
rather than reinterpreted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re
import sys


METHOD = "sentence-spans-v2"
# Boundaries, in one pattern. Each match ends a span:
#   1. terminal punctuation followed by whitespace (a decimal point such as 3.14
#      has no following whitespace and is kept intact);
#   2. a blank line in LF, CRLF or CR style, or U+2029 PARAGRAPH SEPARATOR;
#   3. a single line break that is followed by a Markdown list item or heading;
#   4. a whole Markdown heading line, so the heading ends at its line break.
_NL = r"(?:\r\n|\n|\r)"
_FIRST_NL = r"(?:\r\n|\n|\r(?!\n))"  # a CRLF pair is one break, not two
_LIST_OR_HEADING = r"(?:#{1,6}|[-*+]|\d+[.)])[ \t]"
_BOUNDARY = re.compile(
    r'''[.!?]+["'”’)]*(?=\s|$)'''
    rf"|{_FIRST_NL}[ \t]*{_NL}"
    r"|\u2029"
    rf"|{_NL}(?=[ \t]*{_LIST_OR_HEADING})"
    r"|(?:\A|(?<=[\n\r]))[ \t]*#{1,6}[ \t][^\r\n]*")
# "1. item": the period after a number that starts a line is a list marker.
_LIST_NUMBER = re.compile(r"(?:\A|(?<=[\n\r]))[ \t]*\d+$")

# A single period right after one of these whole words does not end a sentence.
_ABBREVIATIONS = ("Dr", "Mr", "Mrs", "Ms", "Prof", "Fig", "Figs", "Eq", "Eqs",
                  "Sec", "cf", "vs", "e.g", "i.e", "Cf", "Vs", "E.g", "I.e")
_ABBREVIATION_BEFORE = re.compile(
    r"(?<![^\W\d_])(?:" + "|".join(re.escape(a) for a in _ABBREVIATIONS) + r")$")
# "No." is an abbreviation only in "No. 5"; "The answer is No. Then..." splits.
_NO_BEFORE = re.compile(r"(?<![^\W\d_])No$")
_DIGIT_AFTER = re.compile(r"\s+\d")


def _is_abbreviation(text: str, match: re.Match) -> bool:
    if match.group() != ".":
        return False
    if _LIST_NUMBER.search(text, max(0, match.start() - 12), match.start()):
        return True
    before = text[max(0, match.start() - 12):match.start()]  # bounded: avoids O(n^2)
    return bool(_ABBREVIATION_BEFORE.search(before) or
                (_NO_BEFORE.search(before) and _DIGIT_AFTER.match(text, match.end())))


@dataclass(frozen=True)
class SentenceSpan:
    sentence_id: str
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class SentenceCitation:
    source_id: str
    content_hash: str
    sentence_ids: tuple[str, ...]
    method: str = METHOD

    def __post_init__(self) -> None:
        # JSON has no tuples; accept a list so asdict -> json -> constructor works.
        if isinstance(self.sentence_ids, list):
            object.__setattr__(self, "sentence_ids", tuple(self.sentence_ids))

    def to_dict(self) -> dict:
        """JSON-ready form: ``sentence_ids`` becomes a list."""
        return {"source_id": self.source_id, "content_hash": self.content_hash,
                "sentence_ids": list(self.sentence_ids), "method": self.method}

    @classmethod
    def from_dict(cls, data: dict) -> "SentenceCitation":
        """Rebuild a citation from :meth:`to_dict` output; ValueError if malformed."""
        if not isinstance(data, dict):
            raise ValueError("citation must be a dict")
        if set(data) != {"source_id", "content_hash", "sentence_ids", "method"}:
            raise ValueError("citation keys must be exactly source_id, content_hash, "
                             "sentence_ids, method")
        ids = data["sentence_ids"]
        if not isinstance(ids, (list, tuple)) or any(type(i) is not str for i in ids):
            raise ValueError("sentence_ids must be a list of strings")
        for key in ("source_id", "content_hash", "method"):
            if type(data[key]) is not str:
                raise ValueError(f"{key} must be a string")
        return cls(data["source_id"], data["content_hash"], tuple(ids), data["method"])


@dataclass(frozen=True)
class SentenceIndex:
    """Immutable index over one exact UTF-8 source version.

    Offsets are Python character indices, not UTF-8 byte positions. Short IDs are
    local to this index; persist the citation's source/hash/method with those IDs.
    No normalization or truncation occurs. Size limits reject the entire input.
    """

    source_id: str
    content: str = field(repr=False)
    max_characters: int = field(default=1_000_000, repr=False)
    content_hash: str = field(init=False)
    sentences: tuple[SentenceSpan, ...] = field(init=False)
    _positions: dict[str, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.source_id, str) or not self.source_id.strip():
            raise ValueError("source_id must be nonempty")
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("source content must be nonempty")
        if type(self.max_characters) is not int or self.max_characters <= 0:
            raise ValueError("max_characters must be a positive integer")
        if len(self.content) > self.max_characters:
            raise ValueError("source exceeds character limit; no partial index created")
        object.__setattr__(self, "content_hash", hashlib.sha256(
            self.content.encode("utf-8")).hexdigest())
        spans: list[SentenceSpan] = []
        start = 0

        def append(end: int) -> None:
            nonlocal start
            left, right = start, end
            while left < right and self.content[left].isspace():
                left += 1
            while right > left and self.content[right - 1].isspace():
                right -= 1
            if left < right:
                spans.append(SentenceSpan(f"s{len(spans) + 1}", left, right,
                                          self.content[left:right]))
            start = end

        for match in _BOUNDARY.finditer(self.content):
            if not _is_abbreviation(self.content, match):
                append(match.end())
        append(len(self.content))
        object.__setattr__(self, "sentences", tuple(spans))
        object.__setattr__(self, "_positions",
                           {span.sentence_id: n for n, span in enumerate(spans)})

    def cite(self, sentence_ids: tuple[str, ...]) -> SentenceCitation:
        """Bind selected IDs to this source version and validate them immediately."""
        citation = SentenceCitation(self.source_id, self.content_hash, sentence_ids)
        self.resolve(citation)
        return citation

    def resolve(self, citation: SentenceCitation) -> tuple[SentenceSpan, ...]:
        """Return exact spans, rejecting stale, foreign, empty or ambiguous refs.

        Selection order must match source order. Nonadjacent spans stay separate:
        no invented ellipsis or quotation crossing omitted text is returned.
        """
        if not isinstance(citation, SentenceCitation):
            raise ValueError("expected a SentenceCitation")
        if citation.method != METHOD:
            raise ValueError(f"unsupported citation method {citation.method!r}; "
                             f"this index uses {METHOD!r} and cannot reinterpret it")
        if (citation.source_id != self.source_id or
                citation.content_hash != self.content_hash):
            raise ValueError("citation source version does not match")
        ids = citation.sentence_ids
        if not isinstance(ids, tuple) or not ids or any(type(i) is not str for i in ids):
            raise ValueError("sentence_ids must be a nonempty tuple of strings")
        positions = self._positions
        if any(i not in positions for i in ids):
            raise ValueError("unknown sentence id")
        selected = [positions[i] for i in ids]
        if selected != sorted(set(selected)):
            raise ValueError("sentence ids must be unique and in source order")
        return tuple(self.sentences[n] for n in selected)


_DEMO_TEXT = "The pot is blue. The soil is dry. Water it on Friday."


def _demo() -> None:
    index = SentenceIndex("demo", _DEMO_TEXT)
    print(f"Source: {_DEMO_TEXT!r}")
    for span in index.sentences:
        print(f"{span.sentence_id}\t{span.text}")
    citation = index.cite(("s2",))
    print(f"\nCitation to s2 ({METHOD}):")
    print(json.dumps(citation.to_dict(), indent=2))
    for span in index.resolve(citation):
        print(f"\nResolved {span.sentence_id} at characters {span.start}-{span.end}: "
              f"{span.text!r}")


def main(argv: list[str] | None = None) -> int:
    """``neuron-cite`` entry point: no arguments runs a demo; FILE lists its spans."""
    args = sys.argv[1:] if argv is None else argv
    if not args:
        _demo()
        return 0
    usage = ("usage: neuron-cite [FILE]\n  no FILE: print a worked demo\n"
             "  FILE: print 'ID<TAB>text' for each passage of the UTF-8 file")
    if args in (["-h"], ["--help"]):
        print(usage)
        return 0
    if len(args) != 1:
        print(usage, file=sys.stderr)
        return 2
    try:
        with open(args[0], encoding="utf-8", newline="") as handle:
            content = handle.read()
        index = SentenceIndex(args[0], content)
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"neuron-cite: {args[0]}: {error}", file=sys.stderr)
        return 1
    for span in index.sentences:
        print(f"{span.sentence_id}\t{span.text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
