# External C++ copy declarations in LLVM's clang-tidy tests

## Source and question

Use the [LLVM 20.1.8 release](https://github.com/llvm/llvm-project/releases/tag/llvmorg-20.1.8),
commit `87f0227cb60147a26a1eeb4fb06e3b505e9c7261`. Take every
`special-member-functions*.cpp` in its
[cppcoreguidelines test directory](https://github.com/llvm/llvm-project/tree/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines).
These small synthetic declarations require no application context or
external dependencies. The [upstream license](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/LICENSE.TXT)
is Apache 2.0 with LLVM exceptions. Keep source strings and the license
in a private input directory. No upstream C++ files are distributed here.
Read them exclusively as plain text. Do not invoke a compiler, test
runner from LLVM, preprocessor, or clang-tidy.

The [pinned check documentation](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/docs/clang-tidy/checks/cppcoreguidelines/special-member-functions.rst)
concerns consistency across the destructor, copy and move operations
under several policies. A deleted member can count as declared. Some
upstream messages also describe declarations with no function body.
The shared question is whether the class **explicitly declares** each
copy operation. The local tool reports copy declaration forms, status,
pointer fields and source evidence. It does not reproduce the five-member
warning, judge its policy, or obtain an independent pointer-field or
effective-deletion label from this family.

## Predeclared inclusion and labels

Register all named class and struct definitions, in the file order below
and original line order within each file. Include templates, inheritance,
unsupported selections, and every class without a warning. Select the exact
type name. Record all non-class declarations with position and reason.
Two out-of-class destructor definitions and four object declarations
have no separate selected class. The original files remain intact. Check
the entire restricted declaration grammar and fail registration on any
unmapped construct, ambiguous diagnostic, file drift or orphan location.

| Fixture policy | Classes | Messages | Explicitly declared | Missing |
| --- | ---: | ---: | ---: | ---: |
| [Deleted-copy option](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/special-member-functions-allow-missing-move-when-copy-is-deleted.cpp) | 8 | 5 | 6 | 4 |
| [Legacy mode](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/special-member-functions-cxx-03.cpp) | 5 | 3 | 2 | 4 |
| [Relaxed options](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/special-member-functions-relaxed.cpp) | 15 | 6 | 3 | 5 |
| [Default](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/special-member-functions.cpp) | 11 | 6 | 2 | 10 |

Match each explicit `CHECK-MESSAGES` warning by its signed line offset,
one-based column and class name. Extract a positive or negative only when
the corresponding copy operation appears in the present or missing list.
An omitted item stays unlabeled. This leaves 30 primary labels on 15
classes (11 positive and 19 negative). Two relaxed warnings have no
copy label. The 19 silent classes contribute no upstream negatives.
The file with `cxx-03` in its name actually requests C++98. Report its
six direct spelling labels separately from the modern groups. The
inspector uses a C++23 model throughout. No other legacy semantics are
inferred.

The independent, secondary source audit records forms and declaration
coordinates even on silent rows. It accepts only the finite signature
vocabulary in the frozen files and uses no Tree-sitter or analyzer data.
There are 39 classes, 36 ordinary, two templates and one derived class.
Across all 78 copy slots, keep these source-derived comparisons separate
from the upstream labels. The explicit upstream bits and this secondary
extraction agreed wherever both supplied a bit.

## Frozen score

* A positive prediction has an explicit form and a member site inside
  the exact selected record. Implicit declarations have no site and
  count as negative, even if later deleted by a move rule. Compare
  predicted forms and exact sites separately in the source audit.
* The declaration measure accepts a located declaration whose body is
  unavailable, including the companion fact in that same partial record.
  Also report a stricter score accepting only fully complete records.
  An unknown, exception, missing result, malformed record or unstable
  immediate repeat stays unresolved by expected polarity. Report TP,
  TN, FP, FN and both unresolved counts. Denominators include abstentions.
* Repeated declarations under different policy settings are dependent.
  A second summary collapses rows by ordinary, template or derived shape,
  the sorted set of member categories and forms, the copy operation and
  expected polarity. Ignore names, declaration order and class versus
  struct spelling for clustering. Disagreement within a group counts as
  unresolved. There are 19 declaration shapes across all 39 classes and
  22 distinct primary labels.
* Analyze each original file with one fresh Inspector per class. Save
  the first answer before its immediate repeat. Independently replace
  comment bytes with spaces and class names with equal-length neutral
  identifiers, consistently across occurrences. Recheck with the same
  ranges and compare full response rows. This control adds no labels.
* First use the standalone query on the earlier engine with the copy
  module added. Then use `Inspector.at(..., facts="copy_members")` on
  the integrated snapshot. Freeze both snapshots before predictions.
  The protocol records package digests and checks them on entry.
  Save answers before scoring. No later score can replace a first run.

SHA-256 of compact sorted-key ASCII JSON with a trailing LF

* Inputs `bb854ed441ee38f22e342e68feac215d3ca9c66189ba3a4841b3d858219a63c2`
* Labels `9684eccccf35fd13f36d37d12db1ab8039aae1762e5f9bcca5a63df873b4b861`
* Inventory `3373861cf14b2ab1c580a91da8cff93848455d2fb57359ed362258560944199a`

## Reproduction

Set `D` to an empty private directory. Obtain just the four pinned text
fixtures and license. Their SHA-256 locks, filenames and engine pins are
in `public_cpp_members.py`. The protocol itself has no network calls.

```sh
mkdir "$D/raw"
root=https://raw.githubusercontent.com/llvm/llvm-project/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra
dir="$root/test/clang-tidy/checkers/cppcoreguidelines"
for suffix in -allow-missing-move-when-copy-is-deleted -cxx-03 -relaxed ''; do
  name="special-member-functions$suffix.cpp"
  curl --fail --silent --show-error "$dir/$name" --output "$D/raw/$name"
done
curl --fail --silent --show-error "$root/LICENSE.TXT" --output "$D/raw/LICENSE.TXT"
module=evaluation.quality.public_cpp_members
python -B -m "$module" freeze --raw "$D/raw" --inputs "$D/q" --labels "$D/y" --inventory "$D/inventory"
python -B -m "$module" predict --api direct --raw "$D/raw" --inputs "$D/q" --responses "$D/direct"
python -B -m "$module" score --labels "$D/y" --responses "$D/direct" --out "$D/direct-score"
# Change to the integrated checkout with the same protocol.
python -B -m "$module" predict --api public --raw "$D/raw" --inputs "$D/q" --responses "$D/public"
python -B -m "$module" score --labels "$D/y" --responses "$D/public" --out "$D/public-score"
```

For an additional replay, supply the exact new package digest via
`--engine`. It is computed by hashing one compact JSON line for each
sorted Python source under `jstring`, containing the relative POSIX
path and SHA-256 of its UTF-8 text with normalized newlines. Use fresh
response filenames. The unit tests use only self-written examples and
can run without external files.

## Observations after registration

All 39 original class selections produced answers. The standalone query
and integrated public API gave identical response rows. Both had 25
complete records, 11 with declaration evidence but missing a definition,
and three unknowns. There were no changes on immediate repeat, on the
same-length masked controls, or on a fresh process replay. The direct and
public envelopes differ because they include different API and engine IDs.

| Explicit upstream bits | TP | TN | FP | FN | Unresolved positive | Unresolved negative | Matched / total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Modern modes, declaration | 10 | 18 | 0 | 0 | 1 | 1 | 28/30 |
| Modern modes, complete records only | 4 | 14 | 0 | 0 | 7 | 5 | 18/30 |
| Modern modes, distinct labels | 8 | 12 | 0 | 0 | 1 | 1 | 20/22 |
| C++98, declaration only | 2 | 4 | 0 | 0 | 0 | 0 | 6/6 |
| C++98, complete records only | 0 | 2 | 0 | 0 | 2 | 2 | 2/6 |

By modern policy, the declaration measure matched 12/12 default bits,
10/10 deleted-copy option bits and 6/8 relaxed bits. It answered both
explicit labels for 14 of 15 labeled modern classes. The
[remaining derived class](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/special-member-functions-relaxed.cpp#L98-L103)
accounts for both unresolved bits. The local query declines inheritance.
These are small, related examples. Zero observed FP and FN among the
answered declarations does not imply full coverage or a warning rate.

The secondary audit found exact forms and declaration sites for 72/78
slots. This includes 34/36 slots on explicitly labeled classes, 4/4
on messages mentioning neither copy operation, and 34/38 on silent
classes. Besides the derived class, the two remaining unresolved records
are template declarations in the
[default](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/special-member-functions.cpp#L59-L67)
and [relaxed](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/special-member-functions-relaxed.cpp#L71-L79)
tests. The labels give no independent evidence for pointer ownership,
pointer fields, copy implementation behavior, or a software weakness.

| Artifact | SHA-256 |
| --- | --- |
| Protocol | `0850dcf20ae7c6a2af7154e54125c5518fd2dd65d01fd875eeecc57195b15856` |
| Direct engine | `fd9cf3afdcc99becb0e4ab5870016ab4d40ddd2fa5c9c41e491ef7dc4b3115fa` |
| Public engine | `a103c18d9673391cae309d6b066fd08597b89022b2ec0372a4bb623f572b8d34` |
| Direct responses | `1de057d9bbbc291be4a5ec78e5a7c271edb2aa6d8c7328a8443d87bfd12b7117` |
| Public responses | `2409e8dace95e3f9962969e5908590a6f643e24213591ef3836eedf669f7ef5c` |
| Score, both routes | `bd2872105cca2ebfefa8127b46826737b2dc97b798a2d3f1da920e044a278b0a` |

Serial Linux wall times over the 39 original selections, including first
imports, fresh inspectors and repeats, were 87.7 ms direct and 89.3 ms
public. Fresh-process replays took 84.5 ms and 87.9 ms. The control pass
ran later in the same process and benefited from loaded modules. These
times describe this protocol and do not compare with a compiler run.
