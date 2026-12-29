# Copy declarations of a selected C++ class

This exercise reports source declarations for self-contained color swatches
and drawing coordinates. The scope is one named, non-template `struct` or
`class` at file scope with no bases. Neither raw pointer syntax nor the
absence of an explicit member establishes ownership, need for a special
copy policy, access at any particular call, or correctness of a body.

## Interpretation

The local [MITRE CWE 5.1 catalog](https://cwe.mitre.org/data/xml/cwec_v5.1.xml.zip)
describes [1098](https://cwe.mitre.org/data/definitions/1098.html) in terms
of pointer data and associated copy or constructor control. The observable
facts here stop at ordinary non-static pointer fields and the two copy
operations. Their appropriateness cannot be inferred. For
[1045](https://cwe.mitre.org/data/definitions/1045.html), an overriding
destructor remains virtual even if the derived class omits `virtual`.
An implicit destructor is also a declaration. The controls include both
possibilities. No weakness classification is made.

Use C++23 as specified by [WG21 N4951](https://www.open-std.org/jtc1/sc22/wg21/docs/papers/2023/n4951.html)
and its referenced final working draft N4950. The following links point
to the tagged draft sources.

* [Copy constructors](https://github.com/cplusplus/draft/blob/n4950/source/classes.tex#L1260-L1454)
  take a first lvalue reference to the class, possibly cv-qualified.
  Further parameters need defaults. A defaulted copy constructor is
  deleted for an rvalue-reference member.
* [Copy assignment](https://github.com/cplusplus/draft/blob/n4950/source/classes.tex#L1540-L1716)
  also permits a single by-value non-object parameter. A non-static
  reference or a top-level const scalar member prevents defaulted copy
  assignment. A pointer to const and a const pointer have different effects.
* A user-declared move constructor or move assignment deletes each
  implicitly declared copy operation. An explicit default has a different
  origin. [Defaulted definitions](https://github.com/cplusplus/draft/blob/n4950/source/declarations.tex#L5860-L5962)
  can themselves be deleted. No assertion is made that a defaulted body
  was needed, generated or executed.
* [Destructors](https://github.com/cplusplus/draft/blob/n4950/source/classes.tex#L1870-L1886),
  [corresponding declarations](https://github.com/cplusplus/draft/blob/n4950/source/basic.tex#L862-L880)
  and [virtual functions](https://github.com/cplusplus/draft/blob/n4950/source/classes.tex#L3466-L3507)
  explain why a missing keyword in a derived class is insufficient.

## Registered denominator

The independent generator renders 320 combinations. Each uses one of
five fields (ordinary pointer, pointer to const, const pointer, ordinary
scalar, static pointer), four forms of copy constructor and four forms of
copy assignment (implicit, defaulted, deleted, handwritten), and four sets
of declared moves (neither, either or both). The generator varies class
and struct spelling and selects either its declared type name or the
entire specifier, excluding the trailing semicolon.

Add nine field arrangements, eight unrelated declarations, four signature
variants, three declaration-only questions and 18 exclusions. These 362
correlated questions include 341 fully modeled answers, three partial
answers and 18 unsupported inputs. There are 215 expected pointer sites.
There is no compilation, source execution, include resolution, or use
of external examples. The generator computes its labels from author-given
field roles, forms and move declarations, never from a syntax tree.

For each operation, take the explicit declaration when present. Otherwise
a declared move deletes the implicit operation. Only remaining implicit
and explicitly defaulted operations need the field checks. Preserve every
applicable cause at the step reached, in source order. A body counts as
handwritten regardless of its contents. A declaration alone keeps its
location with unknown implementation and makes the answer incomplete.
An unsupported shape requires unknowns and empty evidence. Calls are
outside the exercise.

The old engine observation records the existing public `syntax`, `symbols`
and `types` facts at the same selection. It checks for native copy fields
without treating an unavailable API as a failed prediction. A separate
comparison gives a spelling-only projection the correct source forms
and lets it assume all implicit and explicitly defaulted copies remain
defaulted. Score that projection on the two statuses jointly, only on
complete cases. It quantifies the effect of language deletion rules.

The new query must match the selected site, whole specifier, field names
by location, full field declarations, both forms, statuses, sites and
deletion causes. Coordinates use one-based lines and half-open UTF-8
bytes. Explicit definitions include the complete body or the semicolon
of a default or delete clause. Missing nodes, exceptions, unresolved
modeled cases, extra certainty or missing evidence stay in the results.
Preserve first responses separately from elapsed times.

SHA-256 of compact, sorted-key ASCII JSON with one final LF

* Inputs `22f4cffbaf5b9507bde2cd4c0cccd7234a8e83dadea029a1415c3c943bf51490`
* Labels `9b54f7f70c8b3069805babd25d9bc88dcb4598a070b97d2258240f941e298769`
* Baseline engine `d1fea9f2ec0d03d371e4334e47861efd8749de62875949b70eeee5071775451c`

## Reproduction

Use an empty `$D` and the same protocol in both checkouts, first on the
registered baseline and then with only `jstring/copy_members.py` added.
All output files are created exclusively.

```sh
python -B -m evaluation.quality.copy_members freeze --inputs "$D/q" --labels "$D/y"
python -B -m evaluation.quality.copy_members predict --baseline --inputs "$D/q" --responses "$D/old"
python -B -m evaluation.quality.copy_members score --labels "$D/y" --responses "$D/old" --out "$D/base"
# Switch to the candidate tree.
python -B -m evaluation.quality.copy_members predict --inputs "$D/q" --responses "$D/new"
python -B -m evaluation.quality.copy_members score --labels "$D/y" --responses "$D/new" --out "$D/result"
```

## Reading the public answer

Call `jstring.copy_members.describe(flow, file, node, unit)` at an exact
class or struct specifier or its declared type name. `line` and `byteOffset`
refer to the selection. `record` identifies the full specifier without
the semicolon. Each entry in `pointers` identifies one field by location
and includes the containing `declaration`. A declaration with several
declarators may contribute several fields. A pointer-returning method
contributes none.

`copyConstructor` and `copyAssignment` each have these fields.

| Field | Meaning |
| --- | --- |
| `form` | `implicit`, `defaulted`, `deleted`, `handwritten`, `declared` or `unknown` |
| `status` | Effective declaration category after the supported deletion rules |
| `site` | Explicit declaration or definition in this class, absent for an implicit copy |
| `causes` | Full move declaration sites or field-name sites explaining derived deletion |

A complete answer can report deleted operations. `handwritten` describes
the presence of a body. It says nothing about what is copied. `declared`
preserves an in-class declaration with no definition here. Its `status`
is `unknown` and the whole answer is incomplete, even if the other copy
operation is settled. No search for out-of-class definitions is made.
Under the C++23 rules the implicit definition of certain copies can be
deprecated. Deprecation alone does not delete the operation.

Data fields are restricted to plain fundamental types and simple pointer
or reference declarators. A [static data member](https://github.com/cplusplus/draft/blob/n4950/source/classes.tex#L2493)
does not contribute a subobject. Pointers and references may use the
literal class name, a preceding top-level class declaration, or a simple
[elaborated type](https://github.com/cplusplus/draft/blob/n4950/source/declarations.tex#L1298-L1386).
This permits [pointers to incomplete types](https://github.com/cplusplus/draft/blob/n4950/source/basic.tex#L4424-L4430).
Class subobjects by value, aliases, arrays, parenthesized and function
pointer declarators, templates, inheritance, preprocessing, nested classes,
unmodeled overloads and variadic special signatures are outside the model.
The review assumes otherwise well-formed ordinary declarations. It does
not validate code in function bodies or initializer expressions.

Budgets are 32 KiB and 4,096 syntax nodes per supplied file, 128 member
declarations and 128 named fields per selected class, 64 declarators per
member, eight levels of indirection and 16 special member parameters.
The implementation walks direct class members and selected declarators.
It does not build an inheritance graph or analyze callers. The bounded
checks and output are linear in file and declaration size.

## Saved results and separate counterexamples

Registered protocol SHA-256
`98273c1067c9c09ce3c4668013e68d7957db21e86578611a0474a4ba9e5cf5df`.
All 362 baseline selections had complete syntax facts. No baseline answer
supplied both copy categories. The independent spelling-only comparison
matched 214 of the 341 complete pairs and missed at least one deletion
in the other 127. Its remaining 21 rows were outside the comparison.

The first implementation matched all 341 complete, three partial and 18
unsupported registered rows. This includes the 215 expected pointer
coordinates. The generator and implementation cover the same deliberately
narrow declaration model. This is a controlled check of that model.

Ten subsequent development checks were registered and saved separately.
The first version agreed on four, abstained on five more and accepted a
variadic constructor outside the intended scope. The ellipsis was an
anonymous token missing from the named parameter list. The revised
signature check also examines anonymous tokens. It permits previously
declared class types only through supported indirection and recognizes
static constant-expression pointers as static. The revised version
agreed on these ten checks. They were used in development and do not
increase the registered denominator. The original 362 response rows
were unchanged, and a repeat of the revision was byte-identical.

| Artifact | SHA-256 |
| --- | --- |
| First module | `d51a209885ea8ab1b31fc24a570ba601e4e6e6f23a2bdec77d7d6a41496feaaf` |
| First responses | `2d0b3e8f156379f10fd5a7b7ac6fce803190b0dde6fb28cf9eafc50926fe40f2` |
| Additional development checks | `50854237c50a43d09c406d73e08401c09e1caa0b4c508a39bee81dd85b6a0fa9` |
| First additional responses | `48aff69bfcb9608007a975c7b4a46b108870e900d02ceed45de37b84e4673246` |
| Revised module | `61faae2d0c06de28a01b6b8577b0496edc5c2ca1db615e219ec969f53ce989c2` |
| Revised responses | `7585e9b66634b596e96b625892fd4d49e73dc4b0e0cbd115040e1fc3b87f6d94` |
| Registered score, both versions | `275c183021145a2f905b1f53ab6a5150677e617d12cc9592b1a7cac03f94ff71` |

In one serial Linux process the first run took 126 ms wall time and
19.6 ms in 362 direct calls. The revised run took 122 ms wall time and
20.1 ms in direct calls. Wall time includes a fresh Inspector per row.
On one reused syntax tree with 128 distinct pointer fields, 51 direct
queries took a median of 1.00 ms with a 95th percentile of 1.05 ms.
The 129-field case was incomplete. Timings describe these local checks.
