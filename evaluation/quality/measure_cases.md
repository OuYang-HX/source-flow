# Drawing measures

`measure_cases.cases()` constructs 352 independent, single-file drawing exercises.
Each of Java, JavaScript, TypeScript, TSX, ArkTS, Python, Go, Rust, C, C++ and
SQL has two metrics in each of two splits. Every block of eight has three
over-limit, three within-limit and two protection questions. File names repeat
across isolated inputs. IDs include the language, split, metric and a source
digest. Ranges are zero-based half-open UTF-8 byte offsets. Only the marked
region is graded. The two temporary delimiters disappear before hashing.

## Cyclomatic

The region is one complete function, a Java static method, or one SQL CASE
through END. Width bands use successive early returns. Height bands nest the
next test in each else arm. SQL uses ascending upper bounds for width and
descending lower bounds for height. In each family, the author chooses one
through six simple comparisons before rendering. This gives the decision
count directly, with one decision per if or searched WHEN. Add one for entry.
Three decisions reach the inclusive maximum of four.

Protection examples introduce jumps or switch statements, function values,
closures, match, exception constructs or nested definitions. SQL uses a
simple CASE or a subquery in a condition. These features lie outside this
exercise's counting convention, even where a broader convention could count them.

## Halstead volume

The region contains the full expression after return or SELECT. Calibration
uses unparenthesized sums and differences. Heldout uses grouped factors.
The author records the number of binary operators and both distinct counts
beside each formula. Each binary tree has one more operand than operator.
Count each spelling of a scalar name or unsigned decimal integer as one
operand occurrence and each written plus, minus or multiplication sign as one
operator occurrence. Grouping punctuation contributes nothing. Calls and
indexed reads (SQL calls and scalar subqueries) are protection cases.

Length N counts all occurrences, vocabulary n counts distinct spellings across
both categories. Compare N log₂ n directly to 20 without rounding. The sets
include N = 7, n = 7 (19.65) and N = 9, n = 5 (20.90). Exact equality would
require nᴺ = 2²⁰. Thus n must be a power of two and odd N must divide 20.
Neither N = 1 nor N = 5 allows the required vocabulary to fit in N tokens.
For an equality check with a different maximum, span + span has volume 3.

All keys come from these authored templates and arithmetic alone. Protection
rows have null counts and expect unknown. The unit tests cross-check the
published spans and keys against written tokens without invoking any analyzer.
