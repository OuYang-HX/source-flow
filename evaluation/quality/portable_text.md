# Portable text counts in small C and C++ expressions

## Scope registered before implementation

This exercise checks a selected piece of classroom layout arithmetic under
**C23** or **C++23** rules on the supplied source, without external preprocessing.
Language versions are explicit analysis assumptions. They are never inferred
from an installed toolchain. No source is compiled, executed or linked.

[CWE-135](https://cwe.mitre.org/data/definitions/135.html) concerns length
calculations for wide or multibyte text. The narrow test here is whether the
result of one fixed expression agrees numerically with a **declared unit**
on this particular constant. Only such expressions contribute to the comparison
table. A difference in units alone has no assumed consequence. There are no
claims about application requirements, arbitrary inputs, capacity, runtime
behavior or safety.

### Language basis

* [WG14 N3096](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3096.pdf)
  6.4.4.4, 6.4.5 and 7.30 specify prefixed literals and representable numeric
  escapes. See also [WG14 N3220, 6.4.5](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf#page=80).
  Use only basic characters and explicit numeric code units in C. Avoid
  implementation-defined mappings for other characters. Older C modes, including
  [C11](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=89),
  have different rules for `u` literals and are outside this profile.
* The [C++23 draft on string literals](https://timsong-cpp.github.io/cppwp/n4950/lex.string)
  assigns UTF-8 to `u8` and UTF-16 to `u`. It specifies the effect of numeric
  escapes, universal character names and the final zero. Representable numeric
  escapes supply a single code unit each. In C++ we additionally allow scalar
  universal character names in fixed four- and eight-digit forms.
* The array contains one final zero after the literal data. C23
  [6.5.3.4](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3096.pdf#page=100)
  and [C++23 sizeof](https://timsong-cpp.github.io/cppwp/n4950/expr.sizeof)
  give the size of an array as its element count times the element size.
  `char8_t` has size one in both profiles. In C23 it aliases unsigned char.
  In [C++23](https://timsong-cpp.github.io/cppwp/n4950/basic.fundamental) it
  is a narrow character type. We make no assumption that a machine byte
  has eight bits or that a `char16_t` occupies two machine bytes. The
  `utf8-bytes` count is the number of UTF-8 octets in the encoding.
* [Unicode 16.0, chapter 3](https://unicode.org/versions/Unicode16.0.0/core-spec/chapter-3/)
  defines the three counts. Invalid sequences have no result. An explicitly
  written zero or U+FEFF counts as data. Only the implicit final zero is
  removed. No normalization, grapheme counting, locale or display width enters.

### Eligible selections

The comparison selects the complete returned expression of a single simple
function. Write `S` for a single, prefixed literal, and `T` for one with the
same element type. The target is the literal array itself. A grouped operand
must preserve that type. We admit the following forms.

| Formula | Why the count is fixed |
| --- | --- |
| `sizeof(S) - 1` | UTF-8 only, one machine byte per code unit |
| `sizeof(S) / sizeof(T[0]) - 1` | Same element width cancels, even for UTF-16 |
| `sizeof(S) / sizeof(char16_t) - 1` or its `char8_t` form | C++23 only, exact matching built-in type |

The subtraction follows any division. There are no calls to library functions.
Exclusions include other signatures and statements, external names and macros,
non-basic source characters in literal bodies, adjacent or raw literals, unprefixed
and wide forms, ambiguous escapes and calculations retaining the implicit zero.
The literal alone in a single discarded expression is admitted as an auxiliary
count only. This selection has no operation, measured count, unit or comparison.

The published `TextRequirement` binds a unit to one file and expression node.
The labels independently specify `same-unit`, `equal-count` for distinct units
agreeing numerically, and `different-count` for unequal numbers. No unit is
assumed when the requirement is absent. Known observations carry the exact
standard in `basis` and `assumptions`.

### Frozen validation

The hand-counted table gives scalar, UTF-8 and UTF-16 counts alongside two
independent source spellings. It includes empty and basic labels, composed
and decomposed text, a CJK character, supplementary values, a mixed label,
an embedded zero, a literal U+FEFF and a variation selector. Four more
hand-counted labels exercise C++ universal character names. The generator uses
source encoding only for locations and hashing. It neither parses nor decodes
any target expression.

Each operation is queried once for each of the three external unit requirements.
The 264 comparisons reuse 88 language/source pairs, with identical syntax for
the three requirements. They are not independent source examples.

| Language and formula | Different count | Same unit | Equal count only |
| --- | ---: | ---: | ---: |
| C23 UTF-8 direct | 14 | 10 | 6 |
| C23 UTF-8 element | 14 | 10 | 6 |
| C23 UTF-16 element | 9 | 10 | 11 |
| C++23 UTF-8 direct | 14 | 10 | 6 |
| C++23 UTF-8 element | 22 | 14 | 6 |
| C++23 UTF-16 element | 15 | 14 | 13 |
| C++23 UTF-8 type | 14 | 10 | 6 |
| C++23 UTF-16 type | 9 | 10 | 11 |
| **Total** | **111** | **88** | **65** |

The full denominator is 380 queries on 194 file/source pairs, 116 distinct source
texts. It includes 12 auxiliary literal facts, 8 measurements without a requirement
and 96 controls. The controls comprise 32 unsupported expressions, 32 spelling
boundaries, 12 invalid contracts, 8 language-profile boundaries, 6 budget checks,
4 context checks and 2 selection checks. C accounts for 146 queries and C++ for 234.

The score requires exact evidence, including the source file, one-based line,
half-open UTF-8 byte extents for expression and operand, all three counts,
assumptions, native operation and comparison. A reasoned unknown with all
measurement fields empty is required on controls. Missing roots or nodes,
exceptions, wrong counts, unexpected certainty, unjustified abstentions and
evidence mismatches remain distinct. Missing or reordered rows invalidate the run.
Freeze source, query, labels and scorer before implementing the fact. Seal
predictions before scoring. Retain the first run and any counterexamples.

| SHA-256 | Artifact |
| --- | --- |
| `1f1e2c2cfaee968e9f824bbe130dd21f3f96d2d28321e652303e2f77a32dc23e` | Inputs |
| `d21346b88d39bf7e1dd4a72db0d3f0a38ac78c5c60dbd4294a31c4db3e510e54` | Labels |
| `4dafe3886343166fd997ba5e4d52aafd080935e499e77c39de66f8bf4c67f82c` | Original `units_of_text.py` for the baseline |

From the repository root, with a fresh output directory, run

```sh
mkdir trial
python -B -m evaluation.quality.portable_text freeze --inputs trial/inputs.json --labels trial/labels.json
python -B -m evaluation.quality.portable_text predict --inputs trial/inputs.json --predictions trial/answers.json
sha256sum trial/answers.json
python -B -m evaluation.quality.portable_text score --labels trial/labels.json --predictions trial/answers.json --out trial/score.json
python -B -m unittest -q tests.test_portable_text
```

For the pre-extension comparison use `predict --baseline` on a separate copy
with the original `units_of_text.py` digest above. That switch calls the
ordinary text implementation in the current checkout. A checkout delegating
to the new module no longer represents the old baseline.

## API, limitations and first sealed run

Use `jstring.portable_text.describe(flow, file, node, unit)` for an observation.
For a comparison, pass `requirement=TextRequirement(file, node, required_unit)`
from `jstring.units_of_text`. The three units are `utf8-bytes`, `utf16-units`
and `unicode-scalars`. A known fact reports `basis` and `assumptions` with
its language profile. Unknown facts clear all measurement fields.

One source of at most 16 KiB and 4,096 syntax nodes is admitted. The selected
expression is at most 4,096 bytes and 2,048 nodes. Each grouping site allows
12 nested parentheses. Each text has at most 256 Unicode scalars. Work and
temporary storage are linear in these bounded inputs. The component count
uses strict decoding after assembling the code units. The internal little-endian
serialization of UTF-16 units is fixed for both directions and never used to
infer a target byte order.

Direct spellings are restricted to ASCII letters, digits, spaces and `_.,:+-/`.
A hexadecimal escape must have exactly two digits for UTF-8 or four for UTF-16
after consuming the entire adjacent sequence of hexadecimal digits. C++ universal
names must designate scalars at or above U+00A0. The function may be static
and takes no arguments. It has a simple integer return type or uses `void`
for a standalone literal. Extra declarations or executable statements,
line splices and preprocessing constructs are excluded. One parser limitation
seen in a separate syntax probe is that a tightly spaced `sizeof(char16_t)-1`
can be grouped as a cast inside `sizeof`. The implementation requires an
actual outer subtraction in the syntax tree and leaves this case unresolved.

The original module returned unknown on all 380 selections. The first
extension run matched all 264 comparisons exactly, with the registered split
of 111 different counts, 88 same units and 65 equal counts in distinct units.
These comparisons cover 58 distinct source texts across 88 language/source
pairs. The 111 differing counts cover 43 distinct texts across 64 language/source
pairs. All 20 auxiliary facts matched and all 96 controls remained unknown
with a reason. There were no unavailable selections, exceptions, miscounts,
unexpected determinations or evidence mismatches. Ten separate unit tests
passed. Neither labels nor scoring changed.

| Language | Different | Same unit | Equal count only | Auxiliary | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| C23 | 37 | 30 | 23 | 9 | 47 |
| C++23 | 74 | 58 | 42 | 11 | 49 |

Linux with Python 3.13.18, tree-sitter 0.25.2, tree-sitter-c 0.24.2 and
tree-sitter-cpp 0.23.4 took 88.747 ms for baseline prediction and 102.963
and 107.406 ms for two fresh-process extension passes. Timings include imports,
source parsing, selection and the JSON validity check. The two extension
outputs were byte-identical. The 380 compact fact objects totaled 182,153 bytes.
On the 264 explicit comparisons alone, with contexts and requirements prepared
in advance, the first pass averaged 29.4 µs per query. The median per-call
mean of nine repeat passes was 23.5 µs. These figures describe one environment.

| SHA-256 | Sealed artifact |
| --- | --- |
| `25bc9e2c0850bfe2bd8ecd740558d660b0e7d647511e2494cbdd57f0c2a7cf80` | Generator and scorer |
| `63cc63b57b28f8421334815fd86a145c5e26d3d2d71df45fb866553f420ca879` | Baseline answers |
| `09fdb4064582759eaae06f3f8e710cdc9afaa11045c1c8373a8aee8d378c5b2d` | Analysis module |
| `e21aa1cd9de1de6c320914451a180d8905fdeac030ea076bd33bf50837dff7ce` | First answers |
| `24afd922f4bac1f85aa79a040924379bdc9b15ef6c4734309bbde55c59161b91` | Scored rows |
