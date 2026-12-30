# C++ destructor declarations and virtual dispatch

## Scope and applicability

This exercise concerns source declarations in ordinary C++23 geometry
classes. It does not describe any object use, invocation, linker behavior
or ownership policy. The source strings are never compiled or executed.

[MITRE CWE-1045, version 5.1](https://cwe.mitre.org/data/definitions/1045.html)
lists language-independent applicability and describes a virtual destructor
in a parent with a child whose destructor is nonvirtual. Under the C++ rules
below that combination cannot occur on a well-formed chain of ordinary
classes. A child can omit every virtuality marker and even omit a written
destructor altogether. It still has a virtual destructor when its base
does. An invalid override or unsupported construct yields no evidence for
the catalog condition. **Do not count this exercise as positive coverage
of CWE-1045 in C++.**

The [WG21 editors' report](https://www.open-std.org/jtc1/sc22/wg21/docs/papers/2023/n4951.html)
identifies N4950 as the final C++23 working draft. Its rules provide the
following argument.

1. A class without a user-declared prospective destructor receives a public,
   inline, implicitly declared defaulted destructor. This holds even when
   the last written access label is private.
   See [class.dtor](https://timsong-cpp.github.io/cppwp/n4950/class.dtor).
2. Destructor declarations correspond across the supported classes despite
   having different class identifiers. Each has no parameters. A single
   unnamed `void` parameter is equivalent to an empty list.
   See [basic.scope.scope](https://timsong-cpp.github.io/cppwp/n4950/basic.scope.scope)
   and [dcl.fct](https://timsong-cpp.github.io/cppwp/n4950/dcl.fct).
3. A corresponding declaration in a derived class overrides a base
   virtual function. A function that does this is itself virtual. Applying
   the rule successively gives the result for every admitted chain.
   See [class.virtual](https://timsong-cpp.github.io/cppwp/n4950/class.virtual).
4. A written `override` requires a base function to override. A function
   marked `final` must be virtual and cannot be overridden further. A
   `final` class cannot be a base. These constraints also apply to a
   descendant with an implicit destructor. See
   [class.mem.general](https://timsong-cpp.github.io/cppwp/n4950/class.mem.general),
   [class.virtual](https://timsong-cpp.github.io/cppwp/n4950/class.virtual)
   and [class.pre](https://timsong-cpp.github.io/cppwp/n4950/class.pre).

Ordinary lint checks ask separate questions. Clang-tidy's
[modernize-use-override](https://clang.llvm.org/extra/clang-tidy/checks/modernize/use-override.html)
can replace a redundant written `virtual` on an override. Its
[virtual-class-destructor check](https://clang.llvm.org/extra/clang-tidy/checks/cppcoreguidelines/virtual-class-destructor.html)
checks an access and virtuality policy for polymorphic classes. Having a
different virtual member does not make the destructor virtual.
Neither lint check provides labels for this exercise.

## Query and boundaries

Select a file-scope `class_specifier` or `struct_specifier` without its
trailing semicolon, or its declared type name. Use
`describe(flow, file, node, unit)` with the translation-unit context.
After integration, use
`Inspector.at(file, start, end, facts="destructor_dispatch")`.
Each answer has kind `destructor-dispatch`, a one-based line and a
half-open UTF-8 byte range. A confirmed chain goes from the root to
the selected class. Each row records the class name declaration,
the direct base reference if present and the full in-class destructor
declaration or definition if present. The selected row's properties also
appear at the top level.

* `form` distinguishes `implicit`, `declared` (declaration only),
  `defaulted` (explicit default) and `body` (empty body). The location for
  an implicit declaration is null. A declaration alone establishes
  virtuality without proving a definition elsewhere.
* `access` is the destructor's declared access within its own class. Explicit
  declarations use [class access defaults](https://timsong-cpp.github.io/cppwp/n4950/class.access.general)
  or the last access label. Base inheritance access is independent.
* `writtenVirtual`, `writtenOverride` and `writtenFinal` describe the
  destructor. `classFinal` describes the class. `overrides` means the
  destructor overrides a base's virtual destructor. A first explicit
  virtual destructor can appear below a nonvirtual one.
* `status` is `virtual`, `nonvirtual` or `unknown`. A refusal carries a
  reason, null property values and no partial chain.

The bounded subset assumes standalone declarations in one file without
external preprocessing. Use ordered, unique, unqualified class names and
at most one previously defined direct base per record. Accept empty
records, simple scalar fields, ordinary parameterless void method
declarations or empty bodies, and simple in-class destructors with
optional inline, virtual, nonthrowing spelling and virtuality markers.
Reject unresolved or multiple bases, virtual inheritance, templates,
aliases, nested classes, preprocessing, duplicate or mismatched
declarations, inaccessible direct base destructors, conflicting markers,
pure or deleted destructors, nonempty bodies and unmodeled members.
Private inheritance by itself is supported. No conclusion about a whole
program's validity is intended. Limits are 32 KiB, 4,096 syntax nodes,
32 records, 16 records on one chain and 64 members per class.

## Registered comparison

Hand-authored declaration attributes generate 169 distinct source and
selection pairs. The reference uses the set of explicitly virtual
ancestors supplied to the generator. It never parses a source string to
derive a label. The 137 confirmed selections include 107 virtual and 30
nonvirtual destructors, with 19 implicit, 39 declaration-only, 42 defaulted
and 37 body forms. There are 123 derived selections, 74 actual overrides
and 334 class positions across the expected chains. The remaining
32 controls require unknown. Correlated variations are separate queries.

* Input SHA-256
  `c98e0923b778635bf546cfb30a97934bbbb24c5cef30419cc9adab03a4fbcc6e`.
* Label SHA-256
  `0c99cbd7cd5cc8354e672e0dc5abca77420ed163f7e33a798efc73df54600620`.

Use compact sorted-key ASCII JSON with a final LF. Compare each full
chain, declaration and reference span, selected location, form, access,
markers, override status, direction, completeness and stated assumptions.
Preserve failures and all refusals. Repeat every query and reverse the
case order. The baseline records public `syntax`, `symbols`, `types` and
`copy_members` at the same selections. Copy analysis explicitly excludes
derived records. Record any existing destructor answers separately.
Two spelling-only comparisons are given perfect knowledge of the selected
destructor's written markers. The first uses only the keyword `virtual`.
The second accepts any of its three virtuality markers. Neither comparison
uses ancestor labels. They are scored only on the 137 confirmed cases.

Use fresh output paths each time.

```sh
python -B -m evaluation.quality.destructor_dispatch freeze ledger.json
python -B -m evaluation.quality.destructor_dispatch old old.json
python -B -m evaluation.quality.destructor_dispatch old old-reverse.json --reverse --verify old.json
python -B -m evaluation.quality.destructor_dispatch typed first.json
python -B -m evaluation.quality.destructor_dispatch typed reverse.json --reverse --verify first.json
python -B -m evaluation.quality.destructor_dispatch public public.json --verify first.json
python -B -m unittest discover -s tests -p test_destructor_dispatch.py
```

## First results

| Classification on 137 confirmed declarations | Correct | Missed virtual | False virtual |
| --- | ---: | ---: | ---: |
| Written `virtual` only | 90 | 47 | 0 |
| Any destructor virtuality marker | 119 | 18 | 0 |
| First typed chain analysis | 137 | 0 | 0 |

Every confirmed answer matched the expected form, access, marker flags,
override relation and chain evidence. All 32 guards returned unknown.
The test isolates the difference between a child declaring its own
destructor and that declaration overriding a virtual destructor. Of the
74 overrides, 47 omit `virtual` and 18 omit every virtuality marker.
Neither count is a measure of defects.

The prior queries supplied no direct destructor-dispatch answer in this
sample. Copy analysis was complete on 26 of 169 selections for its own
question, including zero of the 123 confirmed derived selections. No
missing feature was scored as an incorrect old classification.

Both traversals of each protocol matched byte for byte. SHA-256 of the
full old response file is
`d84e04ee7ca0f091c46553afbd124d5f190413218d785d7646708b68dbd6662e`.
The first typed response file has SHA-256
`cdb182f29875e03d8b1b9c50a2e7590464ed4a71bcd268cba119a5d1d4d5f22d`.
The ten unit tests also cover replacing a base declaration without moving
the selected class, sibling isolation, comment placement, a base reference
used as a mistaken selector and exact budget boundaries.

The query checks all declarations in the bounded file. It rejects the
selection if any record falls outside the subset. Earlier records have
one entry each, with up to 16 references to existing chain rows. This
bounds traversal by source size plus the number of records times the
chain limit. There is no persistent table in the adapter.

The median CPU time for a batch of 169 typed queries on a single Linux
worker was 14.169 ms on first access and 11.585 ms on immediate repeat.
The existing typed copy query took 5.050 ms and 3.858 ms respectively on
the same selections. It often stops at the class header and answers a
different question. These measurements cover the two direct calls alone,
with parsing and context setup outside the timed sections. One warm-up
batch preceded five measured batches in alternating order. Public
dispatch, caching, JSON and file I/O were outside this measurement.
