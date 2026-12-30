# Conditional transfer exercises

This source-only panel checks whether existing public facts support five small,
explicit classroom requirements. The interpretations use [CWE 5.1](https://cwe.mitre.org/data/downloads.html)
as a vocabulary. They describe conditional evidence and have no application,
security, vulnerability mapping, or operational performance labels. All source
texts are original teaching material. They are never built, imported or run.
The protocol was designed after the public capabilities existed. It is a
transfer regression on an established engine, independent of the earlier
labelled PR scenarios. It cannot estimate general accuracy on projects.

## Fixed questions

The frozen manifest SHA-256 is
`2895676196e2d38419b2df89322a89bcc1c0648b0860e6cbe83e8dfd5cf35a11`.
Canonical JSON sorts keys, uses UTF-8, two spaces and a final LF. The manifest
includes the exact byte selectors, question stream and separate label stream.
`semantic_cases.py` builds both streams without a parser or engine. Locations
use half-open UTF-8 byte ranges and one-based lines. The selector only receives
the 212 distinct texts. The engine only receives the supplied snapshot,
location, fact and the empty integer domain product where applicable. It sees
neither the oracle statuses nor the comparison policies.

| Contract | Positive | Negative | Abstention | Total |
| --- | ---: | ---: | ---: | ---: |
| 1049 | 8 | 10 | 4 | 22 |
| 694 | 4 | 5 | 2 | 11 |
| 232 | 20 | 20 | 30 | 70 |
| 393 | 20 | 30 | 20 | 70 |
| 394 | 20 | 20 | 30 | 70 |
| Total | 72 | 85 | 86 | 243 |

The integer rows contain ten ports per problem, with seven questions per
language for each requirement. Treat ports as correlated. Repeated text with
different requirements has distinct questions sharing one syntax inventory.
Two block-pressure queries and a Boolean-path pressure case have paper
labels. An incomplete answer stays in its original denominator.

1. [1049](https://cwe.mitre.org/data/definitions/1049.html) uses the single outer
   SELECT statement. The contract binds a table occurrence to a supplied
   row count. Its three inclusive minima apply simultaneously to rows,
   explicit outer joins and immediate SELECT subqueries. The suggested
   1,000,000, 5, 3 minima in the catalog notes and local minimums are separate
   exercises. Scalar and filter subqueries have independently marked ranges,
   including parentheses. Each JOIN extends through its ON condition.
   The designated relation must match the exact FROM location. An absent
   size or stale relation anchor requires abstention. The source inventory
   excludes implicit joins, CTEs and set operations. This exercise says
   nothing about actual cardinality, plans, optimizer work or index use.
2. [694](https://cwe.mitre.org/data/definitions/694.html) uses Java active drawing
   layers. Each layer's mark is a reference-valued key. Only different
   layers on the same board must have distinct keys. Read both keys after
   both stores. At the final return statement, identify the four locals
   by declaration and require both field reads to target the specified field.
   For each Boolean row, compare the objects with the written allocation
   positions from the separate paper heap. A deviation needs distinct
   resources and equal keys in that very row. Two independent may-alias
   summaries do not suffice. No identity rule or namespace means unknown.
3. [232](https://cwe.mitre.org/data/definitions/232.html) asks whether the
   receiver maps an explicitly supplied, unsupported integer mode to the
   required fallback. Parameter names and types are valid. A supported
   value lies outside this question. The fallback and input must be known.
4. [393](https://cwe.mitre.org/data/definitions/393.html) gives a sheet type
   and its independently specified result code. Query the producer, the
   consuming display expression and a separate preview calling the very same
   display declaration with the correct code. Both a wrong code and a
   changed action are required. An unchanged action is a negative here.
5. [394](https://cwe.mitre.org/data/definitions/394.html) supplies a closed
   status-to-layout table and a narrower list of anticipated statuses. An
   ordinary legitimate result outside that list must still select its proper
   layout. An equivalent default is sufficient. An invalid status or a
   status already in the anticipated list requires abstention here. These
   are ordinary modes, independent of any error-status convention.

The integer exercises assume ordinary direct calls with small primitive
integers and no other application state. Unspecified inputs have no
privileged concrete value. Exact result sets on such controls can still
lack a unique answer. No deployment, ambient framework or external data is
assumed. Language ports share paper labels and use ordinary Java, Python,
JavaScript, TypeScript, TSX, ArkTS, Go, Rust, C and C++ syntax.

## Three observations

1. Pinned ast-grep 0.51.4 sees only generic node kinds. The 423 required
   positions are deduplicated within texts. Keep missing positions, candidate
   counts and unlabelled extras separate. Unlabelled positions have no truth
   and cannot be scored as false positives. Use the pinned SQL and ArkTS
   grammars from the existing offline `evaluation.cwe.grammars` workflow.
2. Query the public Inspector at every frozen position, including transport
   misses. Audit the exact file, line, byte range, returned values and relevant
   declarations. SQL uses `syntax.query`, Java identities use `object_paths`,
   ordinary direct calls use `state` with both call and callee evidence.
   The 24 Java `int_summaries` requests separately check complete no-argument
   root methods, called name locations and exact call bounds. They neither
   replace nor increase the primary denominator. An incomplete response with
   reasons is unknown. Missing direct evidence or non-singleton integer
   answers are insufficient. Incorrect assertions or malformed evidence
   are counted as wrong, even on a guard.
3. Compare complete evidence with the supplied requirement. A transport miss
   suppresses the delivered answer while preserving the direct observation.
   Known directions, unknowns and guards have separate counts. A guard can
   be protected by a fully measured precondition or remain unresolved.
   A qualified candidate pair requires at least one anchored correct positive,
   one anchored correct negative and zero wrong or overclaimed observations in
   that language and contract, including supplemental checks. Never add to
   any prior score automatically. All conditional rows remain available to
   review. Thus positiveMissed and negativeRetained are queue counts.
   They do not measure the analyzer's independent classification performance.
   The directional fields correctPositive, correctNegative, incorrectPositive,
   incorrectNegative, positiveUnknown and negativeUnknown do that separately.

## Offline replay

From the source tree with the project's analysis environment, set `AST_GREP`
and `CWE_GRAMMARS` to the pinned offline selector executable and archive
directory respectively. Choose fresh directories for freeze and run.

```sh
python -B -m evaluation.quality.semantic_exercises freeze fixed
python -B -m unittest discover -s tests -p test_semantic_exercises.py
python -B -m evaluation.quality.semantic_exercises run observed
python -B -m evaluation.quality.semantic_exercises verify observed
```

`run()` uses the current engine, records its digest and returns stable data.
The command additionally retains raw first and reverse answers and timings
separately. Repetition uses the same view. Reverse order also reverses requests
inside each fresh view. Use a new output directory for a subsequent engine.
`verify` regrades the two answer streams without invoking an engine or a
selector. Keep external file hashes when comparing versions. All samples and
expected observations are public by construction. Timing uses wall-clock
nanoseconds for this small panel only and excludes review workload claims.
