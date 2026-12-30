"""Independent Java integral storage exercise. No example is compiled or executed."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

BASELINE = "a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53"
DRAW = "93007612a5bf9fb6bb0454a13f20ec22e5534f938e03a3b13ef4e6b0a9859484"
FROZEN = {
    "development": ("17389de1fa45f30940e07ea4ac4d01f4e32d26ccdbc11e22f15bc464f84732d1",
                    "0961560d4e7af81cc17a325ea3ca1dcf9fc6405f7edb976173f8a3858bce7383"),
    "holdout": ("1bece1df58d158ab598cc13447c64bcfcf96efbb5c273b8c7829d470966c9f40",
                "c34c3c6a9c763f02f0f04efad8d43537faffdee903c5abaf87f5e6772b4d63ff"),
}
_SAFE = 2**53 - 1
_BITS = dict(byte=8, short=16, char=16, int=32, long=64)
_FILE = "Palette.java"


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def _engine(directory):
    h = sha256()
    for path in sorted(directory.rglob("*.py"), key=lambda p: p.relative_to(directory).as_posix()):
        content = path.read_text(encoding="utf-8").encode()
        h.update(_encode([path.relative_to(directory).as_posix(), sha256(content).hexdigest()]) + b"\n")
    return h.hexdigest()


def _bounds(kind):
    width = _BITS[kind]
    start = 0 if kind == "char" else -(1 << (width - 1))
    return start, start + (1 << width) - 1


def _store(kind, n):
    """A mathematical residue in the destination's complete integral domain."""
    low, high = _bounds(kind)
    return low + (n - low) % (high - low + 1)


def _op(kind, x, op, y, rhs="int"):
    """Evaluate an integral binary expression before any assignment conversion."""
    shift = op in {"<<", ">>", ">>>"}
    target = "long" if kind == "long" or rhs == "long" and not shift else "int"
    width = _BITS[target]
    if op == "+":
        result = x + y
    elif op == "-":
        result = x - y
    elif op == "*":
        result = x * y
    elif op in {"/", "%"}:
        quotient = abs(x) // abs(y)
        if (x < 0) != (y < 0):
            quotient = -quotient
        result = quotient if op == "/" else x - quotient * y
    elif op == "^":
        result = x ^ y
    elif shift:
        amount = y % width
        if op == "<<":
            result = x * 2**amount
        else:
            source = x % (1 << width) if op == ">>>" else x
            result = source // 2**amount
    else:
        raise ValueError("unexpected operator")
    return _store(target, result)


def _lit(n, kind="int"):
    low, high = _bounds(kind)
    _check(low <= n <= high, "out of range literal")
    return str(n) + ("L" if kind == "long" else "")


def _gold(values):
    # Decimal strings make the private manifest lossless across JSON readers.
    # A large interval is known contiguous, never inferred by sampling.
    # len(range(...)) can overflow Py_ssize_t over a full long domain.
    if isinstance(values, range) and values.stop - values.start > 8:
        _check(values.step == 1, "noncontiguous domain")
        return dict(kind="range", lower=str(values.start), upper=str(values.stop - 1))
    items = sorted(set(values))
    if not items:
        return dict(kind="empty")
    _check(all(type(v) is int and _store("long", v) == v for v in items), "invalid integer truth")
    return dict(kind="finite", lower=str(items[0]), upper=str(items[-1]), values=[str(x) for x in items])


def _example(kind, group, family, body, selection, values, *, params="", helper="", trailer=""):
    prefix = ("// 画板\nclass Palette {\n" + ("  " + helper + "\n" if helper else "")
              + "  static long shade(" + params + ") {\n    " + body + "\n    return ")
    source = prefix + selection + ";" + trailer + "\n  }\n}\n"
    begin = len(prefix.encode())
    span = dict(start=begin, end=begin + len(selection.encode()))
    query = dict(id=sha256(source.encode()).hexdigest(), file=_FILE, source=source, byteOffset=span,
                 line=prefix.count("\n") + 1)
    answer = dict(id=query["id"], group=group, family=family, storage=kind, truth=_gold(values))
    return query, answer


def _standard(t, n):
    def case(group, family, body, selection, values, **options):
        return _example(t, group, family, body, selection, values, **options)

    def lit(x):
        return _lit(x, t)

    def init(value):
        return f"{t} color = {lit(value)};"

    def update(x, op, y, rhs="int"):
        return _store(t, _op(t, x, op, y, rhs))

    lo, hi = _bounds(t)
    # Leave the unsafe long endpoints to the transport and recovery strata.
    low, high = (-(2**31), 2**31 - 1) if t == "long" else (lo, hi)
    base = n if t == "char" else -n
    flag = "boolean wide"
    arg = t + " color"
    yield case("definition", "decimal", init(base), "color", [base])
    yield case("definition", "fold", f"{t} color = {n} * 3 - 1;", "color", [3 * n - 1])
    yield case("definition", "named", f"final int tint = {n}; {t} color = tint;", "color", [n])
    yield case("definition", "lower", init(low), "color", [low])

    yield case("assignment", "later", f"{t} color; color = {lit(high)};", "color", [high])
    yield case("assignment", "replace", init(base) + f" color = ({t}) {high + n}L;", "color",
               [_store(t, high + n)])
    yield case("assignment", "expression", init(base), f"color = ({t}) {low - n}L", [_store(t, low - n)])
    yield case("assignment", "copy", init(base) + f" {t} saved = color; color = {lit(high)};", "saved", [base])

    for delta, bound, symbol, tag in ((1, high, "++", "up"), (-1, low, "--", "down")):
        after = update(bound, "+", delta)
        yield case("update", "prefix-" + tag, init(bound), symbol + "color", [after])
        yield case("update", "postfix-" + tag, init(bound), "color" + symbol, [bound])
        yield case("update", "stored-" + tag, init(bound) + " color" + symbol + ";", "color", [after])
        yield case("update", "snapshot-" + tag, init(bound) + f" {t} old = color{symbol};",
                   "old + color", [_op(t, bound, "+", after, t)])

    for tag, x, op, y, rhs in (
        ("add", high, "+", n, "int"), ("subtract", low, "-", n, "int"),
        ("product", high, "*", 3, "int"), ("divide", low, "/", -1, "int"),
        ("remainder", base, "%", 3, "int"), ("long-add", high, "+", 2**32 + n, "long"),
        ("left", base, "<<", 35, "long"), ("logical", base, ">>>", 3, "int"),
    ):
        yield case("compound", tag, init(x) + f" color {op}= {_lit(y, rhs)};", "color",
                   [update(x, op, y, rhs)])

    yield case("promotion", "sum", init(high), "color + 1", [_op(t, high, "+", 1)])
    yield case("promotion", "long-sum", init(high), "color + 1L", [_op(t, high, "+", 1, "long")])
    yield case("promotion", "right", init(base), "color >> 2", [_op(t, base, ">>", 2)])
    yield case("promotion", "complement", init(high), "~color", [-high - 1])

    for label, mid, value in (("unsigned", "char", -n), ("signed", "short", 65536 - n),
                              ("tiny", "byte", 128 + n), ("big", "int", 2**32 + n)):
        yield case("conversion", label, f"long ink = {value}L;", f"({t}) ({mid}) ink",
                   [_store(t, _store(mid, value))])

    yield case("branch", "split", init(high) + " if (wide) color++;", "color",
               [high, update(high, "+", 1)], params=flag)
    yield case("branch", "equal", f"{t} color; if (wide) color = {n}; else color = ({t}) ({n - 1} + 1);",
               "color", [n], params=flag)
    yield case("branch", "reuse", init(n) + " if (wide) color++; if (wide) color--;",
               "color", [n], params=flag)
    yield case("branch", "join", init(n) + f" if (wide) color = {lit(low)}; else color = {lit(high)};",
               f"color += {n}", [update(x, "+", n) for x in (low, high)], params=flag)

    yield case("bounds", "full", "", "color", range(lo, hi + 1), params=arg)
    yield case("bounds", "lower", f"if (color < {n}) return 1;", "color", range(n, hi + 1), params=arg)
    yield case("bounds", "upper", f"if (color > {n}) return 1;", "color", range(lo, n + 1), params=arg)
    yield case("bounds", "two", f"if (color < 2 || color > {n + 20}) return 1;", "color",
               range(2, n + 21), params=arg)

    near = range(high - 3, high + 1)
    fence = f"if (color < {lit(high - 3)} || color > {lit(high)}) return 1;"
    yield case("parameter", "convert", f"if (ink < {high - 2}L || ink > {high + 2}L) return 0;",
               f"({t}) ink", [_store(t, v) for v in range(high - 2, high + 3)], params="long ink")
    yield case("parameter", "window", fence + " color++;", "color", [update(v, "+", 1) for v in near],
               params=arg)
    yield case("parameter", "product", fence, "color * 2", [_op(t, v, "*", 2) for v in near], params=arg)
    yield case("parameter", "equal", f"if (color != {lit(base)}) return 0;", "color", [base], params=arg)

    for tag, body, params in (
        ("above", f"if (color > {lit(hi)})", arg), ("below", f"if (color < {lit(lo)})", arg),
        ("contradiction", f"if (color >= {n}) return 0; if (color > {n})", arg),
        ("conditional", init(n) + " if (wide && !wide)", flag),
    ):
        yield case("empty", tag, body, "color", [], params=params, trailer="\n    return 0;")

    yield case("call", "identity", init(base), "copy(color)", [base],
               helper=f"static {t} copy({t} x) {{ return x; }}")
    yield case("call", "widen", init(high), "move(color)", [high + 1],
               helper="static long move(long x) { return x + 1; }")
    yield case("call", "local", init(high), "mix(color)", [update(high, "+", n)],
               helper=f"static {t} mix({t} x) {{ x += {n}; return x; }}")
    yield case("call", "isolate", init(high) + " mix(color);", "color", [high],
               helper=f"static {t} mix({t} x) {{ return ++x; }}")

    different = "long" if t != "long" else "int"
    exact = f"static int tone({t} x) {{ return {n}; }} static int tone({different} x) {{ return {n + 1}; }}"
    promoted = f"static int ring(int x) {{ return {n + 2}; }} static int ring(long x) {{ return {n + 3}; }}"
    yield case("overload", "declared", init(n), "tone(color)", [n], helper=exact)
    yield case("overload", "postfix", init(high), "tone(color++)", [n], helper=exact)
    yield case("overload", "binary", init(n), "ring(color + 1)", [n + (3 if t == "long" else 2)], helper=promoted)
    yield case("overload", "cast", init(n), "ring((long) color)", [n + 3], helper=promoted)


def _wide(n):
    low, high = _bounds("long")
    for tag, value in (("high", high), ("low", low), ("positive", _SAFE + n), ("negative", -_SAFE - n),
                       ("safe-high", _SAFE), ("safe-low", -_SAFE)):
        yield _example("long", "transport", tag, f"long color = {value}L;", "color", [value])
    for tag, bound in (("plus", high), ("minus", low)):
        yield _example("long", "transport", tag, f"long color = {n}L; if (wide) color = {bound}L;",
                       "color", [n, bound], params="boolean wide")
    for tag, bound, sign in (("max", high, 1), ("min", low, -1)):
        update = "++" if sign == 1 else "--"
        yield _example("long", "recovery", tag, f"long color = {bound}L; color{update};",
                       "(short) color", [_store("short", _store("long", bound + sign))])
    yield _example("long", "recovery", "literal", f"long color = {_SAFE + n}L;", "(int) color",
                   [_store("int", _SAFE + n)])
    yield _example("long", "recovery", "radix", "long color = 0xffff_ffff_ffff_ffffL;", "color", [-1])


def _rank(seed, key):
    return sha256(seed + b"\0" + key.encode("ascii")).digest()


def _partition(seed):
    """Block all width variants of an operation together before drawing."""
    _check(type(seed) is bytes and len(seed) == 32, "expected a 32-byte draw")
    n = 5 + _rank(seed, "offset")[0] % 8
    bucket = defaultdict(lambda: defaultdict(list))
    seen = set()
    for kind in _BITS:
        for query, answer in _standard(kind, n):
            bucket[answer["group"]][answer["family"]].append((query, answer))
    for query, answer in _wide(n):
        bucket[answer["group"]][answer["family"]].append((query, answer))
    output = {"development": [], "holdout": []}
    for group, families in bucket.items():
        _check(len(families) % 4 == 0, "unbalanced family draw")
        ranked = sorted(families, key=lambda family: _rank(seed, group + "/" + family))
        for i, family in enumerate(ranked):
            split = "holdout" if i < len(families) // 4 else "development"
            for query, answer in families[family]:
                _check(query["id"] not in seen and query["id"] == answer["id"], "duplicate source or ID")
                seen.add(query["id"])
                output[split].append((query, answer))
    for pairs in output.values():
        pairs.sort(key=lambda pair: pair[0]["id"])
    return {name: ([query for query, _ in pairs], [label for _, label in pairs]) for name, pairs in output.items()}


def _syntax(queries):
    from tree_sitter import Language, Parser
    import tree_sitter_java
    parser = Parser(Language(tree_sitter_java.language()))
    for query in queries:
        source = query["source"].encode()
        root = parser.parse(source).root_node
        point = query["byteOffset"]
        span = point["start"], point["end"]
        node = root.named_descendant_for_byte_range(*span)
        _check(not root.has_error and node and node.byte_range == span and node.parent.type == "return_statement",
               "invalid syntax or imprecise selected return expression")


def _check_split(which, queries, labels=None):
    q, a = FROZEN[which]
    _check(q == _digest(queries), "changed query input")
    if labels is not None:
        _check(a == _digest(labels) and [r["id"] for r in labels] == [r["id"] for r in queries],
               "changed labels or order")


def _save(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True, indent=2)


def freeze(seed, directory):
    _check(sha256(seed).hexdigest() == DRAW, "different draw")
    splits = _partition(seed)
    for which, (queries, labels) in splits.items():
        _check_split(which, queries, labels)
        _syntax(queries)
    directory.mkdir()
    for which, (queries, labels) in splits.items():
        _save(directory / (which + "-queries.json"), queries)
        _save(directory / (which + "-labels.json"), labels)
    return {key: len(data[0]) for key, data in splits.items()}


def _safe(value):
    return type(value) is int and abs(value) <= _SAFE


def _domain(gold):
    if gold["kind"] == "empty":
        return "empty"
    if any(not _safe(int(gold[edge])) for edge in ("lower", "upper")):
        return "transport"
    return gold["kind"]


def _shape(fact):
    if type(fact) is not dict or type(fact.get("complete")) is not bool:
        return "missing"
    reasons = fact.get("reasons")
    if type(reasons) is not list or bool(reasons) == fact["complete"]:
        return "invalid"
    return "complete" if fact["complete"] else "unknown"


def _state(gold, fact):
    mode = _shape(fact)
    if mode == "missing":
        return mode
    if "value" not in fact:
        if mode == "complete":
            return "invalid"
        if mode != "unknown":
            return mode
        return {"empty": "empty-withheld", "transport": "json-withheld",
                "range": "range-withheld"}.get(_domain(gold), "unknown")
    if gold["kind"] == "empty":
        return "unreached-claim"
    raw = fact["value"]
    if fact.get("kind") == "integer" and type(raw) is int:
        values = [raw]
    elif fact.get("kind") == "finite" and type(raw) is list and raw and all(type(v) is int for v in raw):
        values = raw
    else:
        return "wrong-kind"
    if any(not _safe(v) for v in values):
        return "unsafe-json"
    if mode != "complete" or len(values) != len(set(values)):
        return "invalid"
    if gold["kind"] == "range":
        low, high = int(gold["lower"]), int(gold["upper"])
        hit = sum(low <= v <= high for v in values)
        if hit != high - low + 1:
            return "omission"
        return "exact" if hit == len(values) else "superset"
    required = {int(v) for v in gold["values"]}
    actual = set(values)
    return "exact" if actual == required else "superset" if required < actual else "omission"


def _interval(gold, fact):
    mode = _shape(fact)
    if mode == "missing":
        return mode
    if "interval" not in fact:
        if mode == "complete":
            return "nullness-only" if fact.get("nullness") in ("maybe", "non-null") else "invalid"
        return "empty-withheld" if mode == "unknown" and gold["kind"] == "empty" else mode
    span = fact["interval"]
    if type(span) is not dict or set(span) != {"lower", "upper"}:
        return "invalid"
    low, high = span["lower"], span["upper"]
    if low is None and high is None:
        return "uninformative"
    if gold["kind"] == "empty":
        return "unreached-claim"
    if any(type(v) is not int for v in (low, high) if v is not None):
        return "wrong-kind"
    if any(not _safe(v) for v in (low, high) if v is not None):
        return "unsafe-json"
    if mode != "complete" or low is not None and high is not None and low > high:
        return "invalid"
    first, last = int(gold["lower"]), int(gold["upper"])
    if low is not None and low > first or high is not None and high < last:
        return "too-narrow"
    if (low, high) == (first, last):
        return "exact"
    if (low, high) == (first if _safe(first) else None, last if _safe(last) else None):
        return "json-one-sided"
    return "one-sided" if low is None or high is None else "wider"


def classify(query, label, record):
    def both(category):
        return dict(state=category, constraints=category)

    if record.get("problem"):
        return both(record["problem"])
    answer = record.get("answer")
    if (type(answer) is not dict or answer.get("language") != "java"
            or any(_digest(answer.get(k)) != _digest(query[k]) for k in ("file", "line", "byteOffset"))):
        return both("misaligned")
    facts = answer.get("facts")
    if type(facts) is not dict:
        return both("missing")
    gold = label["truth"]
    return dict(state=_state(gold, facts.get("state")), constraints=_interval(gold, facts.get("constraints")))


def _time(data):
    if not data:
        return dict(count=0)
    return dict(count=len(data), totalMs=round(sum(data) / 1e6, 3), medianUs=round(median(data) / 1e3, 2),
                p95Us=round(sorted(data)[ceil(len(data) * .95) - 1] / 1e3, 2))


def _observe(inspector, query, elapsed):
    record = dict(id=query["id"])
    try:
        file = query["file"]
        start = perf_counter_ns()
        view = inspector({file: query["source"]})
        answer = view.at(file, **query["byteOffset"], facts="state,constraints")
        elapsed["new"].append(perf_counter_ns() - start)
        # Force a detached copy before observing the same position again.
        record["answer"] = json.loads(_encode(answer))
        start = perf_counter_ns()
        repeat = view.at(file, **query["byteOffset"], facts="state,constraints")
        elapsed["repeat"].append(perf_counter_ns() - start)
        if _digest(repeat) != _digest(record["answer"]):
            record["problem"] = "unstable"
            record["repeat"] = repeat
    except Exception as exc:
        record.update(problem="error", reason=type(exc).__name__)
    return record


def predict(queries, which, engine, *, baseline=False, reverse=False):
    """This phase receives no labels. Only the local analysis package is loaded."""
    _check_split(which, queries)
    directory = (engine / "jstring").resolve(strict=True)
    digest = _engine(directory)
    _check(not baseline or digest == BASELINE, "baseline changed")
    sys.path.insert(0, str(directory.parent))
    try:
        import jstring
        _check(Path(jstring.__file__).resolve().parent == directory, "wrong analysis package")
    finally:
        sys.path.pop(0)
    elapsed = defaultdict(list)
    rows = [_observe(jstring.Inspector, q, elapsed) for q in (queries[::-1] if reverse else queries)]
    rows.sort(key=lambda r: r["id"])
    _check(digest == _engine(directory), "engine changed during measurement")
    return dict(split=which, queriesSha256=_digest(queries), engineSha256=digest, reverse=reverse,
                observationsSha256=_digest(rows), times={k: _time(v) for k, v in elapsed.items()}, rows=rows)


def _verified(queries, labels, report, which):
    _check_split(which, queries, labels)
    _check(report["split"] == which and report["queriesSha256"] == FROZEN[which][0]
           and report["observationsSha256"] == _digest(report["rows"])
           and [r["id"] for r in report["rows"]] == [q["id"] for q in queries],
           "changed, missing or reordered responses")
    return [classify(q, a, r) for q, a, r in zip(queries, labels, report["rows"], strict=True)]


def score(queries, labels, report, which, *, comparison=None):
    current = _verified(queries, labels, report, which)
    old = None
    if comparison is not None:
        _check(comparison["engineSha256"] == BASELINE, "expected pinned comparison engine")
        old = _verified(queries, labels, comparison, which)
    counts = defaultdict(Counter)
    transitions = defaultdict(Counter)
    details = []
    for i, (label, grades) in enumerate(zip(labels, current, strict=True)):
        domain = _domain(label["truth"])
        item = dict(id=label["id"], storage=label["storage"], group=label["group"], domain=domain, grades=grades)
        if old is not None:
            item["baseline"] = old[i]
        for fact, grade in grades.items():
            for group in ("all", "group/" + label["group"], "type/" + label["storage"], "domain/" + domain):
                counts[fact + "/" + group][grade] += 1
                if old is not None:
                    transitions[fact + "/" + group][old[i][fact] + " -> " + grade] += 1
        details.append(item)
    return dict(split=which, denominator=len(queries), queriesSha256=FROZEN[which][0],
                labelsSha256=FROZEN[which][1], engineSha256=report["engineSha256"],
                observationsSha256=report["observationsSha256"], gradesSha256=_digest(details),
                counts=counts, transitions=transitions, rows=details)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    freeze_cmd = commands.add_parser("freeze")
    freeze_cmd.add_argument("--draw", type=Path, required=True)
    run, grade = (commands.add_parser(k) for k in ("predict", "score"))
    for cmd in (freeze_cmd, run, grade):
        cmd.add_argument("--out", type=Path, required=True)
    for cmd in (run, grade):
        cmd.add_argument("--directory", type=Path, required=True)
        cmd.add_argument("--holdout", action="store_true")
    run.add_argument("--engine", type=Path, required=True)
    run.add_argument("--baseline", action="store_true")
    run.add_argument("--reverse", action="store_true")
    grade.add_argument("--observations", type=Path, required=True)
    grade.add_argument("--comparison", type=Path)
    args = cli.parse_args()
    if args.action == "freeze":
        print(json.dumps(freeze(args.draw.read_bytes(), args.out)))
        return
    which = "holdout" if args.holdout else "development"
    queries = json.loads((args.directory / (which + "-queries.json")).read_bytes())
    if args.action == "predict":
        result = predict(queries, which, args.engine, baseline=args.baseline, reverse=args.reverse)
    else:
        labels = json.loads((args.directory / (which + "-labels.json")).read_bytes())
        result = score(queries, labels, json.loads(args.observations.read_bytes()), which,
                       comparison=json.loads(args.comparison.read_bytes()) if args.comparison else None)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "counts", "transitions"}}, sort_keys=True))
    for key, counts in result.get("counts", {}).items():
        if key.endswith("/all"):
            print(key, json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
