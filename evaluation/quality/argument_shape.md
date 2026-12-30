# Early syntax checks on ordinary script calls

## Registered scope

These independent probes use inert drawing functions under JavaScript
and TypeScript grammars. Only parse the supplied text. Never compile,
import or execute the samples. The question concerns a call's written
argument count or a reason to withhold it. It does not ask whether types
are compatible.

The 168 distinct observations include 47 ordinary JavaScript examples,
43 ordinary TypeScript examples and 39 malformed examples per language.
Handwritten labels count direct items, including a whole array or nested
call as a single item. Keep parse failures, unanswered probes and alignment
errors. Only a change from a complete count on an invalid example to a
clean incomplete result counts as a correction. A file refused by the
loader is a separate outcome. Compare all legitimate calls field by field
before and after. Include older script forms with no strict mode directive
to guard against indiscriminate rejection.

The [ECMAScript argument grammar](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-argument-lists)
permits an empty list or a nonempty list with an optional trailing comma.
Unlike an array literal, a direct argument list cannot start with a comma
or skip an argument between separators. Comments and nested commas do
not change direct membership. The [numeric literal grammar](https://tc39.es/ecma262/multipage/ecmascript-language-lexical-grammar.html#sec-literals-numeric-literals)
restricts separator placement and decimal BigInt leading zeros. The
[lexical declaration early errors](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-let-and-const-declarations-static-semantics-early-errors)
exclude a direct let or const binding named let. Do not generalize this to
all contextual keywords or to every binding in a non-strict script.

| Artifact | SHA-256 |
| --- | --- |
| New observations and labels | `7cecb452898f063ad5d190a53b8eb0cb1b08cb975097a29743ccb9919ed3bcf1` |
| Storage baseline | `1b7f630421b380c75adb90bf5479c019b67be405299dbe5751c729703144f8a9` |
| Original 94 arity cases | `525f6dd5587312fb226e35446ae63f3d0ab05e5863e7f04f2160b85b808d514b` |
| Original projected answers | `ab11ed064d3253f92e9715baea7c7a46b9355cd2328572bfe053c30cd5bde37e` |

Repeat the original projected checks and the full public arity responses
at all 94 positions. Also compare all public arity fields on the 208
unchanged argument_slots selections. Those are replay checks, without
importing that experiment's stronger requirements into arity. Reverse
the new traversal order and repeat each query on the same snapshot.

```sh
python -B -m evaluation.quality.argument_shape freeze --out inventory.json
# Before the shared check
python -B -m evaluation.quality.argument_shape baseline --out baseline.json
# With the shared check
python -B -m evaluation.quality.argument_shape candidate --reference baseline.json --out trial.json
python -B -m evaluation.quality.argument_shape candidate --reverse --reference baseline.json --out reverse.json
python -B -m unittest discover -s tests -p test_argument_shape.py
```

## Integration and limits

The independent check accepts one item already reached by the existing
bounded ordinary-module walk. For script syntax invoke
`argument_shape.check_item(item)` on arguments, formal_parameters,
number and variable_declarator nodes. A failed check raises the normal
Unresolved exception. There is no new root traversal and no result cache.

Inspect direct list children for a missing element before a comma,
ignoring extras such as comments. Leave arrays untouched. Check numeric
separator neighbors in the corresponding radix, reject separators in
leading-zero integer parts, and reject decimal BigInts with extra leading
zeros. These checks depend on token spelling alone and perform no
conversion. Only a simple lexical binding named let is rejected by the
additional declaration check. This is a bounded guard against specific
early errors. It does not implement all strict-mode, dialect or compiler
checks.

## Trial results

The unmodified baseline and the independent trial gave identical public
answers on all 90 legitimate probes. On the 78 malformed probes, 32 files
were already refused by the loader. The remaining 46 received complete
counts on the baseline. The trial withheld all 46 with reasons and no
count or issue claims. This includes 20 comma examples, four lexical
bindings, 20 invalid numeric spellings in the caller and two invalid
default expressions. No cases were removed. Both traversal orders agreed.

All 94 original public responses and all 208 arity responses at the prior
argument_slots positions stayed equal field by field. The original
projection remained identical. A separate replay with the standalone
argument_slots module preserved its response digest
`dca57f01b46b96b0a7b00e8a9cd42ffedd05cb13dd01a9ba6a2a3e1302ed9c54`.

| Observations | Response SHA-256 |
| --- | --- |
| New probes before checks | `27cdef8c6fd47d40dd16b071dee54119d481848063c9b2b75ede390b13fd3901` |
| New probes after checks | `9576828ec90e688357eae8e33bb3cd8f1a1a1a57bfed6206bc9c46c91df19bdb` |
| All original public arity facts | `bd69d8e32970197c4f0eef25957f0139ed16ea4f45e55d5df5cb1c96c6d2c55b` |
| Public arity on slot positions | `0ebac6c9990c348f23252d199621bebcea3861c0e870b09ca8c5de9ad51f868a` |

The single-core Linux trial used a temporary copy of the engine. The first
integration called the helper on all named script nodes. A second trial
restricted dispatch to the four relevant kinds and reused the kind in
the existing checks. Their responses matched exactly. For 136 loaded
examples the first baseline run spent 24.972 ms creating inspectors and
querying them, then 1.655 ms repeating those queries. The first trial
used 21.380 and 1.535 ms. These individual measurements do not establish
a speed change.

The extra work is visible when bypassing Inspector's answer cache. In a
separate nine-repeat check on a script with 128 additional small functions,
median internal arity calls for JavaScript and TypeScript took about
0.60 and 0.85 ms before the change and 0.78 and 1.17 ms with the first
integration. The four-kind dispatch took about 0.76 and 0.87 ms in a
subsequent run. Repeated public calls in these runs were around 9–10 µs.
The measurements are for inert examples and vary with machine load.
