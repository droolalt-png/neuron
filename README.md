# Neuron

## What this is

Neuron is an experiment in whether a system can learn from research papers and use what it learned on a later task. The prototype runs. Achieving that goal is still an open problem.

This first public snapshot contains one small part of the prototype, and not the research-learning system itself. Given a source text, `sentence_evidence.py` assigns IDs to passages so a citation can point back to the exact words in that version of the source. Whether those words support a claim is a separate question. It uses only the Python standard library.

## Install

Python 3.10 or newer.

```sh
pip install git+https://github.com/droolalt-png/neuron
```

Or from a clone:

```sh
git clone https://github.com/droolalt-png/neuron
cd neuron
pip install .
```

You can also skip installing and copy `sentence_evidence.py` into your project.

## Quick start

```python
import json
from sentence_evidence import SentenceCitation, SentenceIndex

text = "Dr. Smith measured 3.14 units. The soil was dry. Water it on Friday."

# 1. Index one exact version of a source.
index = SentenceIndex("notes-2026", text)
for span in index.sentences:
    print(span.sentence_id, span.start, span.end, span.text)

# 2. Cite passages by ID (IDs must be in source order).
citation = index.cite(("s2",))

# 3. Save the citation as JSON.
saved = json.dumps(citation.to_dict())
print(saved)

# 4. Later: load it and resolve it back to the exact words.
loaded = SentenceCitation.from_dict(json.loads(saved))
for span in index.resolve(loaded):
    print("resolved:", span.text)

# 5. If the source changes, the old citation is rejected, not silently moved.
revised = SentenceIndex("notes-2026", text.replace("dry", "damp"))
try:
    revised.resolve(loaded)
except ValueError as error:
    print("rejected:", error)
```

## Command line

```sh
neuron-cite             # prints a short worked demo
neuron-cite paper.txt   # prints "s1<TAB>text" for each passage of a UTF-8 file
```

`python sentence_evidence.py` and `python -m sentence_evidence` do the same without installing.

## How splitting works, and known limits

This is a deterministic sentence-like splitter, not a linguistic parser. A passage ends at:

- `.`, `!` or `?` (with any closing quotes or brackets) followed by whitespace or the end of the text. A decimal such as `3.14` stays intact.
- A blank line, in `\n`, `\r\n` or `\r` style, or a Unicode paragraph separator (U+2029). A single line break does not split.
- A line break before a Markdown heading (`# `) or list item (`- `, `* `, `+ `, `1. `, `1) `), and at the end of a heading line.

A period after these whole words does not end a passage: `Dr`, `Mr`, `Mrs`, `Ms`, `Prof`, `Fig`, `Figs`, `Eq`, `Eqs`, `Sec`, `cf`, `vs`, `e.g`, `i.e` (and `Cf`, `Vs`, `E.g`, `I.e`). `No.` counts only before a number, as in `No. 5`.

Limits: other abbreviations (for example `et al.`, `approx.`) will split. A line that starts with a number and a period, such as `2020. Then`, is treated as a list item. Offsets are Python character indices, not UTF-8 byte positions. Text is never normalized or truncated; input over `max_characters` (default 1,000,000) is rejected whole.

## Citation format

`citation.to_dict()` gives:

```json
{
  "source_id": "notes-2026",
  "content_hash": "<sha256 of the UTF-8 source>",
  "sentence_ids": ["s2"],
  "method": "sentence-spans-v2"
}
```

Sentence IDs (`s1`, `s2`, ...) are local to one source version, so a citation is only valid with its `source_id`, `content_hash` and `method`. Resolving rejects a different source, a changed source, unknown, repeated or out-of-order IDs, and a different method.

`sentence-spans-v2` is the current method. v1 (the first snapshot) split paragraphs, abbreviations and Markdown differently, so the same text got different IDs. v1 citations are rejected rather than reinterpreted; re-create them against v2.

## Run tests

```sh
python -m unittest -v
```

The tests include this README's quick start, which is executed as written.

## Roadmap

- More of the prototype will be published as its parts stabilize.
- Nothing here promises a date or a final shape.
- Reports of splitting mistakes on real papers are welcome as issues.

## License

MIT. See `LICENSE`.
