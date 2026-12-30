# Local documentation and parameter positions

## Question and interpretation

Select an exact function declaration or definition in a supplied UTF-8
snapshot. Which local source spans document that declaration under its
specified profile? Is the stripped source empty? Where a profile uses
ordinary parameter tags, which of those name a present value parameter?

The query inspects source structure only. An absent local comment says
nothing about external documentation, inherited descriptions, generated
pages, design decisions or technical quality. A missing tag reports a gap
in this particular list of spellings. No rule requires authors to use such
tags. An unmatched spelling may represent a rename or an unrelated name.
It cannot establish either history or author intent.

Use `doc_bindings.describe(flow, file, node, unit)` or, after integration,
`Inspector.at(file, start, end, facts="doc_bindings")`. Select the entire
function node, including its body and any Java annotations included by
the parser. A direct ECMAScript export wrapper stays outside the selection
and participates in attachment. The query explicitly uses the profiles
below. In particular, JSDoc and Doxygen results are conditional on the
stated conventions. There is no project-wide inference of tool settings.

## Profiles

* **Java** selects a method and uses the
  [JDK 21 standard doclet convention](https://docs.oracle.com/en/java/javase/21/docs/specs/javadoc/doc-comment-spec.html).
  A preceding documentation block may have whitespace before the method
  or its annotation. Multiple possible blocks or an intervening ordinary
  comment leave ownership unresolved. A triple slash has no special status
  in this profile. Generic parameter tags and inherited prose are outside
  the supported binding syntax.
* **Python** uses a function's first statement as in
  [PEP 257](https://peps.python.org/pep-0257/). Allow parentheses, adjacent
  ordinary string literals, Unicode and raw prefixes. Bytes, formatted
  strings, tuples and later strings do not supply this documentation.
  See [Python string syntax](https://docs.python.org/3.12/reference/lexical_analysis.html#string-literal-concatenation).
  Escaped nonraw literals outside the subset yield unknown. No escape
  evaluation or docstring parameter convention is assumed.
* **JavaScript, TypeScript and TSX** select an ordinary function declaration
  under a local [JSDoc placement convention](https://jsdoc.app/about-getting-started).
  Use one adjacent block opening with slash and exactly two stars, with
  at most one intervening line break. A plain comment or a blank line
  separates the block. Allow simple
  [JSDoc parameter tags](https://jsdoc.app/tags-param), optionally with a
  single type name in braces. Optional names and nested properties in the
  [TypeScript JSDoc reference](https://www.typescriptlang.org/docs/handbook/jsdoc-supported-types.html)
  are outside this binding subset.
* **Go** selects a top-level function. Require a contiguous comment group
  ending on the preceding line. A blank line or code before a trailing
  comment ends the group. Directive groups receive no positive answer.
  See [Go doc comments](https://go.dev/doc/comment).
* **Rust** selects a function item. Use the grammar's outer documentation
  markers, both line and block. Blank lines and ordinary comments are
  whitespace. File-level inner markers do not belong to the function.
  Explicit attributes and function-body inner attributes are excluded.
  See [Rust comments](https://doc.rust-lang.org/reference/comments.html)
  and [attribute scope](https://doc.rust-lang.org/reference/attributes.html).
* **C and C++** select a top-level function definition. The explicit local
  [Doxygen block profile](https://www.doxygen.nl/manual/docblocks.html)
  accepts one adjacent `/**` or `/*!` block, or contiguous leading `///` or
  `//!` lines. A blank line or ordinary comment separates them. A trailing
  marker with `<` does not describe the next function. Permit ordinary
  [parameter commands](https://www.doxygen.nl/manual/commands.html#cmdparam)
  with either command prefix and simple direction indicators.
  Preprocessing, remote targets and merged declarations are excluded.

## Answer

Locations use one-based lines and half-open UTF-8 byte offsets. The
`declaration` location is the complete selected function. Each
`documentation` location includes the delimiters, excludes a line
comment's line terminator, and preserves order. A Python location encloses
the string expression without surrounding parentheses. `empty` is a
whitespace check after removing the delimiters and any profile-specific
block line decoration. A parameter tag alone counts as content. This is
a source measure, with no rendering or assessment of prose.

An answer of kind `doc-bindings` distinguishes `attached`, `absent` and
`unknown`. A known attachment with unresolved parameter syntax is partial
and carries reasons with `complete=false`. No parameter conclusions are
reported on unconfirmed ownership or unsupported tag syntax.

* `parameters.status` is `checked`, `not-applicable` or `unknown`. Only the
  first has comparable rows. An absent comment and the Python, Go and
  Rust profiles have no parameter-tag check.
* `formals` lists simple declaration name locations in order. Each
  `tags` entry stores its name location in `site` and a zero-based formal
  `index`, or null when unmatched. Name comparisons are case-sensitive.
* `missing` lists formal indices with no local tag. `duplicate` lists
  every tag index after the first occurrence of its spelling, including
  repeated unmatched names. `unmatched` lists every tag index with no
  current formal. The two tag-index lists can overlap.
* Use one plain value-parameter tag per logical line. Ambiguous grammars,
  code examples, unsupported tags, destructuring and unsupported signatures
  produce no partial match list. Positions come from the supplied snapshot
  only. Never return comment bodies or name strings.

Limits include 64 KiB per file, 8,192 syntax nodes, 32 neighboring comment
nodes, 8 KiB of associated text, 128 lines, 64 parameter tags and the
existing direct-call signature bounds. No sample is imported, compiled or
executed. All declarations are hand-written classroom drawing text.

## Independent registration

Source markers specify the exact selections, documentation spans, formal
names and tag names. The generator strips them before any syntax query,
measuring byte offsets on the resulting source. Reference matching uses
those independent labels. No candidate implementation is needed to
register the 166 unique selections.

| Java | Python | JS | TS | TSX | Go | Rust | C | C++ |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 19 | 17 | 22 | 21 | 21 | 10 | 12 | 22 | 22 |

Expect 96 attachments including 24 partial answers, 50 absent declarations
and 20 refusals. The 105 documentation spans include multi-line groups.
Ten attachments are empty. The 54 checked signatures cover 101 formal
positions and 65 tag names, including 61 missing formals, 12 duplicate
tag indices and 19 unmatched tag indices. Parameter checks are
inapplicable on 68 selections and unknown on 44.

Input SHA-256 `e41b3bf346514bfe64ebeeb354268c69ad83295b2f994a40f5b5bcf63f950068`.
Label SHA-256 `1058eb3b5846ca4feaf742f5d62bfbac7a0815b321483602fd47ec67ff26bcf3`.
Use sorted, compact ASCII JSON with a final LF. Score ownership, exact
spans, emptiness, the complete ordered parameter answer, assumptions and
refusal reasons. Repeat each request and verify the full output in reverse
query order.

Retain old public `syntax`, `symbols` and `parameters` answers at every
selection. Separately, a uniform control counts the immediate previous
syntax sibling as documentation if it is any comment. Compare this
control only on the 146 resolved attachments and absences. It does not
represent a prior analyzer's prediction.

Use fresh output paths for every invocation.

```sh
python -B -m evaluation.quality.doc_bindings freeze ledger.json
python -B -m evaluation.quality.doc_bindings old old.json
python -B -m evaluation.quality.doc_bindings old old-reverse.json --reverse --verify old.json
python -B -m evaluation.quality.doc_bindings typed first.json
python -B -m evaluation.quality.doc_bindings typed reverse.json --reverse --verify first.json
python -B -m evaluation.quality.doc_bindings public public.json --verify first.json
python -B -m unittest discover -s tests -p test_doc_bindings.py
```

## Results and limits

The first typed run matched all 72 complete attachments, 24 partial
attachments, 50 absences and 20 ownership refusals. All 105 comment or
string spans and all checked name positions matched. This is a closed,
hand-authored set with correlated variations. It supplies no estimate
of how often these profiles apply to other sources.

The old role query was complete for 148 selections. None of the three
old queries returned local documentation. The separate preceding-comment
control found 81 of 96 attachments, missed 15, correctly excluded 21 of
50 absences and incorrectly associated 29. Its denominator excludes the
20 unresolved cases.

Additional checks after the first run found a stale-node exception when
an updated snapshot failed to parse. The revised query checks the new
root before consulting its source bytes. It also refuses ambiguous Go
comment groups sharing a line, conflicting Rust inner and outer markers,
and documentation inside Java modifiers. Inline parameter comments in
a signature can now keep the preceding documentation while withholding
the tag comparison. These supplemental checks leave the registered
labels and all recorded answers unchanged. Eleven focused tests passed.
The original and revised runs both match in both traversal orders.

* Full old output SHA-256
  `de34edc86c7d5faef0467742c860e9d921ca78bb6144fe97bfef0f88eecdf188`.
* Full first and revised typed output SHA-256
  `c6c9488c9db2919866e67b4ae4421aedd9107c013269c24164fc438524671ed7`.

A single Linux worker used one CPU. Median process time across seven
batches of 166 typed queries was 11.331 ms on first access and 9.499 ms
on immediate repeat after one warm-up, alternating order. Timings exclude
parsing, creating the analysis context, public dispatch, JSON and grading.
The query scans the bounded file for unsupported line or preprocessing
syntax and inspects the selected declaration plus nearby syntax. It
keeps no cross-snapshot cache. Comparisons use a bounded spelling map
and preserve source order.

This subset deliberately leaves out general markup rendering, inherited
or cross-file documentation, complex tag types, optional and nested tag
names and alternate parameter conventions. A public replay can verify
the typed results after dispatcher integration using the command above.
