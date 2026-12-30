# What does sizeof measure?

## Registration

This exercise describes one selected C11 or C++17 `sizeof` in a small, self-contained
translation unit. It measures storage in bytes, without inferring runtime values,
the number of elements in a caller's array, or the host ABI. No diagnostics are
assigned. The generator constructs source and expected spans from separate pieces
of text. It imports no parser or engine when producing inputs or scoring answers.
Never compile, run, or import the fragments.

An ordinary array operand retains its array type here. Its total size is the
element size times every bound. An array parameter is adjusted *at declaration*
to a pointer to the outer array's element type. For example, the second bound
in a two-dimensional parameter describes the array pointed to. It contributes
no multiplier to the pointer's own size. See C11 draft N1570
[6.5.3.4](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=108)
and [6.7.6.3 ¶7](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=151),
and C++17 draft N4659
[expr.sizeof](https://github.com/cplusplus/draft/blob/n4659/source/expressions.tex#L2702-L2763)
and [dcl.fct](https://github.com/cplusplus/draft/blob/n4659/source/declarators.tex#L1335-L1350).

The optional `DataModelContract(file, expression, models)` refers to the exact
node in the current snapshot. It names one to three distinct ordered profiles.
The independently registered byte counts below assume 8-bit bytes, no integer
padding, and the storage width of `void *` for the ordinary object pointers
modeled here. Neither the language nor an ABI abbreviation alone supplies all
these assumptions.

| Profile | char | short | int | long | long long | pointer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ILP32 | 1 | 2 | 4 | 4 | 8 | 4 |
| LP64 | 1 | 2 | 4 | 8 | 8 | 8 |
| LLP64 | 1 | 2 | 4 | 4 | 8 | 8 |

With no contract, a complete answer describes the object and provides an empty
`values` list. With a contract, every requested value must be justified. An
unrepresented scalar width, an unsupported operand, or an invalid request yields
an incomplete answer without a partial target.

## Fixed denominators and scoring

The generator fixes 400 distinct queries, with 200 for each language.

* The matrix crosses seven integral spellings, eleven declaration shapes, two
  profile settings and two languages, giving 308 queries. Parentheses rotate
  across the declarations. The shapes include arrays of pointers, pointer
  parameters and parameters written with fixed or unspecified first bounds.
* There are 18 type operands and 18 additional binding and profile exercises.
  These include multi-declarator statements, block shadowing, cv-qualification
  and individual or reordered profiles.
* The 56 mandatory abstentions cover unmodeled bounds and declarations, source
  and product limits, complex operands, unsupported widths, identity mismatches,
  preprocessing and wrong selection. These controls include deliberately
  invalid requests and fragments. An abstention conveys no judgment of validity.

The 344 positive queries contain 178 pointer, 94 array and 72 scalar measurements.
156 request shape alone. The remaining 188 ask for all three profiles (184),
two profiles (2), or a single profile (2). The expected declaration is the
identifier, with a null declaration for a type operand. The operand is the
ungrouped identifier or the whole type descriptor. Evidence uses one-based
lines and half-open UTF-8 byte spans. `pointerDepth` counts all pointer layers,
including the one added by parameter adjustment. `declaredExtents` retains
source order and a null for an omitted bound. `extents` drops only the adjusted
outer bound. `objectKind` describes the outermost measured type.

The input order is deterministic by SHA-256. The first response and immediate
repeat must agree. The score checks the exact query location, completeness and
reasons, all of the above evidence, assumptions, canonical unqualified base type,
origin and ordered integer byte values. Abstentions require a nonempty reason,
unknown kind and origin, and empty evidence, assumptions and values. Parse gaps,
exceptions, instability and missing answers remain in the denominator. The
candidate first call is timed separately from construction, repeat and scoring.

The reference is `data_models` via `Inspector.assess` on the fixed 0.19.0
engine. Its API compares two or three profiles and returns decimal strings for
the entire selected expression. Only numeric values on the 186 supported-label
queries with at least two profiles enter the comparison. The predictor cannot
read the labels, so it also requests ordinary controls with two or three profiles.
These extra calls count toward timing only. The 214 rows outside the comparison
remain in the inventory. The baseline provides no declaration metric. Timings
of this public entry point and of a fact called with a prepared unit have
different scopes.

| Registration | SHA-256 |
| --- | --- |
| Reference engine | `155ae25121c718f2f9a6d940e75f36a3ee3aa4a86efbe9aa4c1e357942d67e7c` |
| Inputs | `1306e992ddc0083f0c2a33b37904ba9a7d01884add97f0b9c1343e71e08830bf` |
| Labels | `cd65d45f4a35b839a02599b09eaff4fae9df0e64bf98fffbe561ec09844a7762` |

## Reproduction

Run from the repository root with an empty scratch directory in `D`. Each write
requires a fresh path. Use the same frozen protocol against the reference tree
for the baseline, with `--baseline` after `predict` and separate output paths.
Seal the first responses before scoring. Engine fingerprints cover sorted
relative Python paths and their content digests under `jstring`.

```sh
python -B -m evaluation.quality.size_measure freeze --inputs "$D/q" --labels "$D/y"
sha256sum "$D/q" "$D/y" evaluation/quality/size_measure.py
python -B -m evaluation.quality.size_measure predict --inputs "$D/q" --responses "$D/r"
sha256sum "$D/r"
python -B -m evaluation.quality.size_measure score --labels "$D/y" --responses "$D/r" --out "$D/score"
python -B -m unittest tests.test_size_measure
```

## Observations after registration

The reference, first candidate and reviewed candidate ran sequentially in
separate Python processes with Python 3.13.18, tree-sitter 0.25.2, tree-sitter-c
0.24.2 and tree-sitter-cpp 0.23.4. Each candidate added only the selected
`size_measure` module to the reference engine. The responses include the
engine digest. Timings are observations from these runs, with no speed ratio
inferred across the different entry points.

| Run | Comparable values | Full candidate score | Calls timed | Sum of first calls | Predictor wall time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference | 12/186 | — | 230 | 48.458 ms | 92.049 ms |
| First candidate | 186/186 | 400/400 | 400 | 19.599 ms | 143.392 ms |
| Reviewed candidate | 186/186 | 400/400 | 400 | 23.058 ms | 150.890 ms |
| Independent replay | 186/186 | 400/400 | 400 | 23.530 ms | 165.332 ms |

All 12 reference answers were direct type operands. It abstained on 174
comparable selections. Both candidates returned exact evidence on 156 locals,
56 ordinary parameters, 114 adjusted parameters and 18 type operands. Each
abstained on all 56 controls. The reviewed answers and their repeats were
identical to the first candidate's answers on all 400 rows. These exercises
measure the declared subset only. They give no estimate for arbitrary programs.

Two additional regression methods failed on the first implementation **after**
the registered run. Reserved spellings such as `__LINE__` could pass as ordinary
objects. A type operand could bypass checks on the containing function's
parameter list. The first implementation also declined a fixed array initialized
by a string literal. The revision shares the scope check, excludes possible
implementation-reserved names and accepts a string initializer independently
of the declared bound. Inferred array lengths remain unsupported. See
[N1570 6.10.8](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=193)
and [N4659 lex.name](https://github.com/cplusplus/draft/blob/n4659/source/lex.tex#L590-L611).
All ten unit methods passed after review. These supplementary probes are
outside the frozen denominator.

| Artifact | SHA-256 |
| --- | --- |
| Frozen protocol | `cc604048bb0dee15cf76ad207603a844c3323b9db8a0fd85b9e928bcd6cbf1e5` |
| Reference responses | `891bb4a27e6e964188170ce1fcdab76b69c47dd4879b02fb41e7a84ee0b19cc6` |
| First module | `179deccc41c5565810b08cfacca696c549d966c09eaef63df20655d09d4ac1f5` |
| First responses | `003607ba10617be54fd1373aa32098197c911b9e676f48141cba1364a6871c6e` |
| Reviewed module | `e34d6b87d8706aed60395cdf7b6c6db84ad03682c7c586443b2470eaa3cd5cb7` |
| Reviewed and replayed responses | `00c94bb46f2d7670c557c5f4e9ed1b4b4b57c492caf03abe6b5c8de89f0b3d63` |
| Each candidate score | `e6e1340b104fd7d06e436902e4bc4f90cfa6e64a8981c38eeca2a5740c0b878b` |

## Applicability and cost

Select the exact `sizeof_expression` and call
`jstring.size_measure.describe(flow, file, node, unit, contract=...)`. The
implementation reuses `data_models` profiles and cross-checks simple names
against the unit's bindings. It extends lookup locally for array and nested
pointer declarators by following enclosing blocks and declaration points.
Compound declarations are separated by declarator. An array of pointers is
supported. An explicit parenthesized pointer-to-array, a function pointer,
references, inferred or variable bounds, array bracket qualifiers, aliases,
record layout, templates, expression operands beyond a grouped identifier,
and preprocessing are outside the subset. Syntax and declaration checks assume
ordinary well-formed classroom source. They cannot establish full translation
or link validity.

The walk accepts one ordinary function, at most 16 KiB of source and 2,048
syntax nodes. The selected expression may span 1 KiB and 256 nodes. Further
caps include 64 body levels, 24 grouping levels, 32 parameters, 32 declarators
per declaration, eight explicit stars and eight array bounds. Bounds are
positive unprefixed decimal literals through 65,535 with a product at most
1,048,576. The first parameter bound may be omitted. Under these fixed limits
the fact uses a bounded tree walk and lexical lookup, with at most three model
lookups and no dependence on the number of elements beyond integer arithmetic.
