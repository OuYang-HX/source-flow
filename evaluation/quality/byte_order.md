# Place values of paper numbers

## Claim and selection

Each of two or four independent channels supplies one ordinary integer
in the closed interval [0, 255]. A classroom formula makes a paper
number from these inputs. Compare its mathematical return value with
the unsigned base-256 number in the supplied external order. This
describes numeric significance only. It makes no inference about
machine memory, runtime data, developer intent or a defect. No sample
is compiled, imported or executed. No CWE credit is assigned.

Select the complete returned expression in a single ordinary function.
For Rust this can be its tail expression. Bind
`ByteOrderContract(file, node, channels, required)` to that expression.
The tuple `channels` lists the distinct formal **name nodes** in
external order and must cover the whole parameter list. The public
contract uses their exact half-open UTF-8 spans, as in
`{"channels":[{"start":a,"end":b},{"start":c,"end":d}],"required":"little"}`
with integer offsets in place of the letters. The first supplied
channel has weight one for `little` and the largest weight for `big`.
Changing source names or term order does not change this convention.

A `byte-order` answer with `status=exact` reports `inputs` of 65,536
or 4,294,967,296. A comparison of `equivalent` covers every point.
`different` means at least one point differs. It includes a witness
with input codes, expected unsigned value and actual mathematical
value. The zero vector still gives zero on both sides. An unsupported
request gives `unknown`, reasons and no partial claim.

* `slots` are the low two or four digits, least significant first.
  Each includes its index, weight, contributing channel indices,
  `whole`, `mixed` or `empty` kind and one channel index when whole.
* `order` describes these low slots only. An exact permutation can
  be `little`, `big` or `permuted`. Other layouts are `irregular`.
  A regular low layout alone does not prove numeric equivalence.
* `channels` gives declaration and read spans plus whole-slot weights.
  `repeatedChannels` occupy multiple whole slots. `missingChannels`
  contribute no output bit at any weight. A repeated lexical read may
  be idempotent. `emptySlots` lists zero low digits.
* `bitSources[j]` is a nonnegative mask of the inputs whose disjunction
  is output bit j. Input bit k of channel i has index 8i+k. All bit
  indices start at the least significant bit. `higherBits` records
  possible ones above the low slots. `signCopyBits` records output
  positions whose source set changes if all extensions use zero fill.
  `mayBeNegative` tests the signed result independently.
* `result` gives the model's `bits`, signed interpretation and
  `widthKind`. Only `fixed` is a fixed-width storage claim.
  `minimum` is a portable precision guarantee, `bounded` a nonnegative
  proof bound and `number` the 32-bit integer interpretation of an
  exact primitive Number. Large witness values outside exact JSON
  integer range use decimal strings.

## Supported language assumptions

Use one well-formed file without external preprocessing, additional
declarations or shadowing. Require ordinary closed scalar signatures
that admit **all** 256 values on each channel. The analysis excludes
a directly signed eight-bit input. Explicit narrowing inside the
expression can still turn the upper half of the domain negative.

| Language | Scalar model |
| --- | --- |
| Java | Primitive integral types, promotion to int or long, explicit integral casts and ordinary widening returns. See [JLS §5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html) and [§15.19](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.19). |
| Go | Predeclared fixed-width integers, including byte, in a closed package. See [Go numeric conversions](https://go.dev/ref/spec#Conversions_between_numeric_types) and [operators](https://go.dev/ref/spec#Operators). |
| Rust | Explicit i8 through i64 and u8 through u64 for intermediate conversions. See [Rust shifts and integer casts](https://doc.rust-lang.org/reference/expressions/operator-expr.html). |
| C and C++ | Ordinary signed or unsigned integer declarations. Use guaranteed precision only. Refuse dependent promotions and any possibly lost or negative value. See [C11 N1570 §§5.2.4.2, 6.3.1 and 6.5.7](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf), [C++ fundamental types](https://eel.is/c++draft/basic.fundamental) and [shifts](https://eel.is/c++draft/expr.shift). |
| Python | Annotated ordinary built-in int values without operator hooks. Prove nonnegative results below 2⁶⁴. See [Python expressions §§6.8–6.9](https://docs.python.org/3/reference/expressions.html#shifting-operations). |
| TypeScript, TSX, ArkTS | Explicit primitive number inputs and result, exact 32-bit bitwise interpretation, unsigned normalization via `>>> 0`. See [ECMAScript Number operations](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-numeric-types-number-unsignedRightShift) and [ArkTS advanced operators](https://developer.huawei.com/consumer/en/doc/harmonyos-guides/arkts-language-guide-advanced-operators/). Plain untyped JavaScript is a guard. |

## Exhaustive argument

For a bitwise OR of input bits, its response to each individual set
input bit identifies its whole source set. Start with one source per
input bit. A fixed shift moves positions. A constant mask clears some
positions. A widening conversion copies zeros or the previous sign
position. A narrowing conversion drops positions when its semantics
are known. An OR combines source sets. Addition is admitted only when
no output position can have two summands set, so there is no carry.
Restricted positive powers of 256 act as exact shifts.

By induction each accepted operation preserves bitwise OR and zero
on all input vectors. Therefore the 16 or 32 unit vectors determine
the result on the entire box, including correlations between repeated
reads. A reachable negative output differs from the required
nonnegative number on some unit vector. Otherwise ordinary binary
representation is unique. Check the first differing unit vector in
channel order, low bits first. This proof would fail for variable
masks, general multiplication or addition with possible carries.

## Preregistration

The oracle records integer place values independently of the parser.
For each unit digit it uses those weights, retained digit masks and
explicit signed interpretations to calculate a numerical result.
It transposes those results into input masks. The reference order is
calculated separately by repeated multiplication and addition.
Read positions use the generated spellings only in this test ledger.

The 273 distinct file, source, selector and contract combinations
include 102 equivalent, 91 different and 80 required refusals. Of
the determinate cases, 142 have two inputs and 51 have four. The low
layouts comprise 89 little, 27 big, 9 other permutations and 68
irregular cases. Four cases involve surviving sign copies. Six allow
a negative return. These categories can overlap. Digests cover
sorted compact ASCII JSON with a final LF.

* Inputs `5a8beac08f331cc0ceaa9d45a6c11e33056e3142ee29b9eafd55f0ed19bd7e55`
* Labels `2526c0fd352ef964b7d3f3587d0a67e9c09b59d1096ba30fc8a3234b62e121f6`

Preserve every original answer and compare all registered fields,
including locations, the complete bit map, witnesses, completeness,
reasons and presence of assumptions. Count unresolved, direction,
evidence and refusal failures separately. The previous public
queries record availability and alignment at the same expression.
A literal or single operation result cannot substitute for a channel
map. Repeated and reversed queries must reproduce every response.
Use fresh destination paths, with the public check after integration.

```sh
python -B -m evaluation.quality.byte_order freeze ledger.json
python -B -m evaluation.quality.byte_order old old.json
python -B -m evaluation.quality.byte_order old old-reverse.json --reverse --verify old.json
python -B -m evaluation.quality.byte_order typed first.json
python -B -m evaluation.quality.byte_order typed reverse.json --reverse --verify first.json
python -B -m evaluation.quality.byte_order public public.json --verify first.json
python -B -m unittest discover -s tests -p test_byte_order.py
```

## First measurements and limits

The previous facts aligned on all 273 selected expressions. Six
single-shift facts completed. No channel comparison was available.
The first new implementation matched all 102 equivalent, 91 different
and 80 unknown records, including all evidence and directional
witnesses. Both query orders and immediate repeats agreed byte for
byte. These are registered classroom formulas and do not measure
accuracy on an arbitrary program.

Two supplementary checks found cases outside the ledger that needed
stricter handling. The first candidate accepted a Rust cast immediately
before a left shift, where a [type path can take generic arguments](https://doc.rust-lang.org/reference/paths.html#paths-in-types).
The revision requires parentheses to disambiguate such a cast. It
also rejects an incompatible [Python source encoding declaration](https://docs.python.org/3/reference/lexical_analysis.html#encoding-declarations).
The revised module preserves the original ledger responses exactly.

A separate numerical review inspected all 3,904 unit vectors from
the recorded output maps and verified 488 declaration and 488 read
locations. The 142 two-channel cases reduced to 40 distinct maps,
signed interpretations and required orders. A further check covered
all 65,536 pairs for every such map. This checks the numerical
consistency of the evidence. The original preregistered comparison
is what checks the source-to-map step. The four-channel proof uses
the OR argument above without iterating 2³² values.

Limits include 16 KiB of source, 1,024 syntax nodes, 256 nodes in the
selected expression, 24 nested expression levels and literal shift
counts from 0 through 63 subject to language constraints. Rust shifts
must fit the left width. C and C++ shifts and conversions must fit
the guaranteed range. Java and typed Number shifts follow their
effective masked counts. Go shifts preserve the left operand type.
Mask literals use a restricted decimal or hexadecimal subset.
Scaling by 1, 256, 65,536 or 16,777,216 requires a proven fitting
nonnegative result. Slots above a narrow result word have no stored
bits. The signed interpretation is always recorded separately.

| Sorted output | SHA-256 |
| --- | --- |
| Registration | `944d683298087544f7ba8e8e4137d59e2e8a68f9edc47246d1556fedddfe12b7` |
| Old public facts | `3a6cacdb9986471b9af9d62c4e773f03f4fc879f18ef5f542c55197b3438633d` |
| First and revised direct facts | `c7c07be770a5fada2be3f7ac6d4529824e0fbef4be57613b9e8e6ede6f09fc2f` |

The direct query took a median 90.610 ms per batch of 273 first
calls and 67.388 ms for repeats. A separate allocation pass measured
a median per-query Python allocation peak of 10,658 bytes and a
maximum of 33,882 bytes. Native allocations and prior snapshot
storage are outside that measurement. The existing literal-call
query declined these selections and took 1.563 ms and 0.873 ms
respectively. The workloads answer different questions.

Use Python 3.13.5 on one Linux CPU. Prepare the inspector, exact
selection, flow, unit and contract before timing. Measure process CPU
nanoseconds around two direct calls to each fact, verify their
answers agree, alternate fact and case order and discard one warm-up.
Report the median of five batch sums. Start and stop Python allocation
tracing around each first query in a separate pass. Timings exclude
parsing, public dispatch, serialization and memory tracing.

The revised module used for this measurement has SHA-256
`48a89710cf85dfcb3190f119efb36f673c5cd3d9fd804fd01dc4918b93c3f6d6`.
Its declaration and return helpers from `predicate_table.py` have
SHA-256 `6f2983f9e7c7ab99b2caae263d835673bf4cf441f6cc7173b1641aabf8077f42`.
