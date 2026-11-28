# Neuron

## What this is

Neuron is an experiment in whether a system can learn from research papers and use what it learned on a later task. The prototype runs. Achieving that goal is still an open problem.

This first public snapshot contains one small part of the prototype, and not the research-learning system itself. Given a source text, `sentence_evidence.py` assigns IDs to passages so a citation can point back to the exact words in that version of the source. Whether those words support a claim is a separate question. It uses only the Python standard library.

## Install

Python 3.10 or newer.

```sh
python -m pip install git+https://github.com/droolalt-png/neuron
# or, with uv:
uv pip install git+https://github.com/droolalt-png/neuron
```

The distribution name is `neuron-sentence-evidence`; the module you import is `sentence_evidence`.

Or from a clone:

```sh
git clone https://github.com/droolalt-png/neuron
cd neuron
python -m pip install .   # or: uv pip install .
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

# 2. Cite passages by ID, as a tuple or list (IDs must be in source order).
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

The last line prints:

```text
rejected: source text has changed since this citation was made (hash mismatch); re-index and cite again
```

### Indexing files

The content hash covers the exact characters of the text. To index a file, use `SentenceIndex.from_file("paper.txt")`. It reads UTF-8 with `newline=""`, so CRLF and CR line endings are kept, and `source_id` defaults to the file name. If you read the file yourself, use `open(path, encoding="utf-8", newline="")`, and always load the same source the same way: Python's default text mode turns `\r\n` into `\n`, which gives a different hash and offsets than a `newline=""` read. Invalid UTF-8 raises `ValueError`.

`SentenceIndex(...)` raises `TypeError` for a non-string `source_id` or content, and `ValueError` for empty or whitespace-only strings.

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
- A line break before a Markdown heading (`# `) or list item (`- `, `* `, `+ `, `1. `, `1) `), and at the end of a heading line. Heading and list passages keep their Markdown markers (`# Title`, `- one`), because a span is the exact source text.

A period after these whole words does not end a passage: `Dr`, `Mr`, `Mrs`, `Ms`, `Prof`, `Fig`, `Figs`, `Eq`, `Eqs`, `Sec`, `cf`, `vs`, `e.g`, `i.e` (and `Cf`, `Vs`, `E.g`, `I.e`). `No.` counts only before a number, as in `No. 5`. `et al.` continues the passage when the next character is `(`, `[`, a lowercase letter or a digit (`Jones et al. (2021) reported`), and ends it before a capital letter (`by Smith et al. We then left.`).

Limits: other abbreviations (for example `approx.`) will split. A line that starts with a number and a period, such as `2020. Then`, is treated as a list item. Offsets are Python character indices, not UTF-8 byte positions. Text is never normalized or truncated; input over `max_characters` (default 1,000,000) is rejected whole.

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

Sentence IDs (`s1`, `s2`, ...) are local to one source version, so a citation is only valid with its `source_id`, `content_hash` and `method`. Resolving rejects, with a message saying what differs, a different source (`citation is for source 'X' but this index is 'Y'`), a changed source (hash mismatch), unknown, repeated or out-of-order IDs, and a different method.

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
