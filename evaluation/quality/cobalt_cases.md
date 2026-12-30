# Cobalt drawing arithmetic

The module emits UTF-8 source strings only. Each language has 16 calibration
and 8 holdout regular exercises, evenly divided between the two known labels.
Each split adds two outside-model exercises per language. These are structural
examples without runtime inputs. Language variants of a template share a split.

The tables specify selected decimal tokens, the entry parameter and call sites
by hand. The printer records return spans as it writes text. All positions are
zero-based byte ranges with an exclusive end. Repeated uses of one declaration
contribute one origin. Calls at separate positions retain separate spans.

For each digest, project rows in frozen order, sort object keys, serialize compact
JSON without ASCII escaping and append LF to every row before hashing UTF-8.
Input fields are id, file, language, source, start, end, group and split.
Label fields are id, expected, origins and hops.

Run from the root with
`python3 -B -m unittest discover -s tests -p test_cobalt_cases.py`.
