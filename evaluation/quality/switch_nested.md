# Nested switch route evidence

## Registered scope

This second protocol fixes 338 full switch selections in eight grammars before changing
the implementation. The inputs are 141 distinct UTF-8 texts, reused for different file
types and for queries on both inner and enclosing switches. There are 254 selections
with a direct answer, 48 where normal call completion matters and 36 refusal controls.
No source is imported, compiled or run. The first [switch protocol](switch_routes.md)
retains its own denominator and all previous evidence.

An unlabelled break leaves the nearest switch or loop. Continue targets the nearest
enclosing loop even across a switch. See [Java §14.15–16](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.15),
[ECMAScript statements](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-break-statement),
[Go branch statements](https://go.dev/ref/spec#Break_statements),
[C11 draft §6.8.6.3](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)
and [C++ break](https://eel.is/c++draft/stmt.break).
Go requires an explicit [fallthrough](https://go.dev/ref/spec#Fallthrough_statements)
to the next clause. The TypeScript, TSX and ArkTS rows use the ECMAScript ordinary
statement subset and check syntax portability only.

## Independent model and scoring

The generator composes finite sets of possible completions. It consumes break and
continue at lexical owners, merges branch outcomes, propagates return and handles
missing defaults. A pre-test loop may skip its body. A loop without a condition can
leave through a break. Repeating a normal iteration adds no new completion under the
independent structural choice model. The generator records the lexical spans during
rendering, before any parsing. Its reference logic uses no CFG and no analyzer output.
The SHA-256 fingerprints in the script are checked before each run.

Structural paths start at a dispatch header, independently of function entry, runtime
values, branch correlations or termination. The original assumptions for normal scalar
evaluation and independent branches remain fixed. Ordinary standalone calls have
two interpretations. The lower interpretation stops at each call. The upper permits
a normal continuation. Agreement across all group answers permits a direct result.
If the two differ, require the original fields to abstain with an empty group list.
Only the separate `underNormalCalls` projection may provide the upper result, with
the explicit additional assumption that standalone statement calls return normally.
No such projection is allowed on direct or guard cases. Guards include using a call
as a value, nested argument calls and the 65th statement call. Exactly 64 such calls
are tested within budget. No callee names participate in analysis.

The checks cover UTF-8 header ranges, order, default, terminal groups, every positive
witness edge and containment in the source arm. The baseline dominance graph fixes
the evidence coordinates. Each recorded jump must have one matching transfer edge.
A break leaves its owner's span and a continue remains within the loop. Direct positive
paths avoid call blocks. A path whose existence requires normal call completion must
visit a call block. TP, FP, TN, FN and abstention count only nonfinal routes, separately
for direct and conditional results. Full selection scores additionally check the last
group, positions, evidence and assumptions. A correct abstention on guards never
increases direct coverage. Preserve the entire response of every old direct answer.
Repeat each query and reverse order within the same set of texts.

## Replay

Use a fresh output directory and a checkout with the original engine for `old`.
Preserve the result when replacing just the implementation. Public mode requires
the existing `switch_routes` dispatch. Output files use exclusive creation.

```sh
python -B -m evaluation.quality.switch_nested freeze ledger.json
python -B -m evaluation.quality.switch_nested old baseline.json
python -B -m evaluation.quality.switch_nested old reverse-old.json --reverse --verify baseline.json
python -B -m evaluation.quality.switch_nested typed first.json --old baseline.json
python -B -m evaluation.quality.switch_nested public public.json --old baseline.json --verify first.json
python -B -m evaluation.quality.switch_nested public reverse.json --old baseline.json --reverse --verify first.json
python -B -m unittest discover -s tests -p 'test_switch_routes*.py'
```

Performance is measured on one CPU with process time around `describe`. Parse and
prepare a fresh query context before timing, then measure its first and repeated
query. Discard a warm-up batch and alternate direction over five measured batches.
Recheck exact answers each time. Measure Python allocation peaks separately with
tracemalloc. Repeat the first protocol with its own frozen full responses.

## Review of the first run

The new corpus enriches specifically for nested syntax with standalone calls. Its
rates describe this constructed set. No held-out labels or upstream samples entered
design or measurement. The fixed input digest is
`941b324625b468ecc114522d8daa80d97e2dc25819bd20c0b207ec4d22ef721b`,
and the label digest is
`938c87ab9622242fdbed3c8a3f309009251d7547746a1fc783e37ac1ecaeb793`.

| Unit | Original | First candidate |
|---|---:|---:|
| Direct full selections | 40 / 254 | 254 / 254 |
| Direct positive nonfinal routes | 8 / 64 | 64 / 64 |
| Direct negative nonfinal routes | 24 / 174 | 174 / 174 |
| Direct unresolved nonfinal routes | 206 | 0 |
| Conditional projection, positive nonfinal routes | 0 / 48 | 48 / 48 |
| Main result correctly unresolved on those conditional selections | 48 / 48 | 48 / 48 |
| Full refusals with separate default fact | 36 / 36 | 36 / 36 |
| Default fact | 338 / 338 | 338 / 338 |

The 254 direct selections include 16 with only a terminal clause. There were zero
direct FP or FN among issued answers. The 48 conditional projections are all positive
by construction and do not measure specificity. All 40 previous direct responses
remained identical. Every added direct response requires at least one standalone
call in the selected syntax. An independent check against the original graph found
the expected owner relation for all 314 break and 40 continue occurrences, including
36 break occurrences in guards. Selections on nested switches can share syntax.
All 216 earlier selections, including the earlier unknowns, produced byte-identical
full responses under the first protocol. The two protocols have separate totals.

| SHA-256 of canonical output | Artifact |
|---|---|
| `56edc4d94d0e87e3ba6344ec4f8e7e140be3e2482f9fb3b72086a57cf9f97b7a` | Registered inputs and labels |
| `73e5111021d04550ba6dad4311424b8350bb9df6a13c1bf5d884918008997f11` | Original public responses and graphs, both directions |
| `4f875cb0beba00f6375b739855439c6349b023c04dbb18bfef88e6f1c8a10077` | Initial typed results and both public directions |
| `2e9855e5030398cb437f7b6e9968baa2611449d98c857bf936a05a9e170d2022` | First protocol, both versions |

## Scope and cost

The implementation accepts a standalone plain identifier call with up to eight
simple identifier, numeric or Boolean arguments. It verifies one statement block
and one ordinary successor per call. Calls in values, receiver expressions, nested
calls, handler edges and ambiguous transfers remain unresolved. Conditional answers
cover the whole switch when any route requires the additional assumption. Direct
positive witnesses avoid all calls. An upper search with no path also proves absence
in the lower model. Both results describe direct structural paths. Even a literal
condition may have both structural successors. These facts do not establish actual
entry, execution, normal termination or a defect.

The bounded CFG is shared with the earlier implementation. With V blocks and E
edges, the additional audit uses O(V + E) time and storage plus at most 64 ancestor
steps per local jump. Each nonfinal clause may require a second breadth-first search
inside the same arm, with O(V + E) worst-case work and space per search. The limit
is 64 clauses for route evidence and 64 standalone calls in the selected subtree.

The single-CPU paired diagnostic alternated independent old and new contexts.
These are medians over five measured passes after warm-up, in microseconds per
direct query. They exclude parsing and public dispatch.

| Corpus | Original first | Candidate first | Original repeat | Candidate repeat |
|---|---:|---:|---:|---:|
| Earlier 216 | 171.18 | 171.67 | 63.01 | 63.24 |
| Nested 338 | 48.37 | 237.28 | 36.57 | 88.04 |

Most nested original queries declined before graph construction. For the complete
nested batch the measured first-query median went from 26.30 ms to 84.27 ms.
Separate tracemalloc runs measured median first-query peaks of 6,108 and 22,460
bytes for the nested set, and 15,136 and 15,352 bytes for the earlier set. These
are local timing and Python allocation observations, without a general latency
guarantee.
