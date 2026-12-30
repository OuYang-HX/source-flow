"""Source-only Go counter updates with an independent integer oracle."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from time import perf_counter_ns


_FILE = "paint/board.go"
_WIDTHS = tuple(prefix + str(k) for prefix in ("int", "uint") for k in (8, 16, 32, 64))
_ALIASES = {"byte": "uint8", "rune": "int32"}


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _engine():
    import jstring
    root = Path(jstring.__file__).resolve().parent
    h = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        h.update(encode([path.relative_to(root).as_posix(), sha256(path.read_text(encoding="utf-8").encode()).hexdigest()]))
    return h.hexdigest()


def _limits(name):
    canonical = _ALIASES.get(name, name)
    n = int(canonical.removeprefix("u").removeprefix("int"))
    low = 0 if canonical.startswith("u") else -(2 ** (n - 1))
    return canonical, n, low, low + 2 ** n - 1


def _bounds(low, high):
    return dict(lower=str(low), upper=str(high))


def _runs(numbers):
    spans = []
    for value in sorted(set(numbers)):
        if spans and spans[-1][1] == value - 1:
            spans[-1][1] = value
        else:
            spans.append([value, value])
    return [_bounds(a, b) for a, b in spans]


def _oracle(typ, observations):
    """Independent signed interpretation of the low n bits of the mathematical result."""
    name, n, low, _ = _limits(typ)
    before, math = zip(*observations, strict=True)
    bits = [x & (2**n - 1) for x in math]
    stored = [v - 2**n if low < 0 and v >= 2**(n-1) else v for v in bits]
    equal = [x == y for x, y in zip(math, stored, strict=True)]
    return dict(storageType=name, storageBits=n, before=_bounds(min(before), max(before)),
                mathematical=_bounds(min(math), max(math)), stored=_bounds(min(stored), max(stored)),
                storedIntervals=_runs(stored), preservation="all" if all(equal) else "some" if any(equal) else "none")


def _full(typ, math_low, math_high, *, before=None):
    """For surjections proved separately by translation or residue coverage."""
    name, bits, lo, hi = _limits(typ)
    return dict(storageType=name, storageBits=bits, before=_bounds(*(before or (lo, hi))),
                mathematical=_bounds(math_low, math_high), stored=_bounds(lo, hi),
                storedIntervals=[_bounds(lo, hi)], preservation="some")


def _point(raw, start, end):
    return dict(file=_FILE, line=1 + raw.count(b"\n", 0, start), byteOffset=dict(start=start, end=end))


def _example(typ, prefix, update, *, inputs=None, params="", extra="", suffix="", header="",
             policy="ordinary", result=None, boundary=None, cast=False):
    """Use exactly one marker at the intended declaration. Derive byte anchors before parsing."""
    start = "// 画板\npackage paint\n" + header + "func arrange(" + params + ") " + typ + " {\n" + prefix
    _check(start.count("§") == 1, "one declaration marker required")
    before, rest = start.split("§")
    decl = len(before.encode())
    start = before + rest + "\t"
    end = start + update
    tail = end + "\n\treturn size\n" + suffix + "}\n"
    raw = tail.encode()
    pos, stop = len(start.encode()), len(end.encode())
    sources = {_FILE: tail}
    if extra:
        package = "paper" if policy == "different-package" else "paint"
        sources["paint/types.go"] = f"package {package}\n" + extra + "\n"
    span = _point(raw, pos, stop)
    actual = None
    if inputs is not None:
        actual = []
        for arg, lo, hi in inputs:
            p = raw.index(arg.encode(), raw.index(b"arrange("))
            actual.append(dict(start=p, end=p + len(arg), lower=str(lo), upper=str(hi)))
    returned = raw.index(b"size", stop)
    query = dict(file=_FILE, sources=sources, selection=span["byteOffset"], inputs=actual, policy=policy,
                 returned=dict(start=returned, end=returned + 4))
    if policy == "partial":
        query["selection"]["end"] = pos + 4
    if cast:
        query["cast"] = dict(start=pos + len(b"size = "), end=stop)
    if boundary:
        return query, dict(**span, boundary=boundary)
    match = re.match(r"size\s*(\+\+|--|\+=|-=|\*=|/=|%=|=)", update)
    _check(match and result and raw[decl:decl+4] == b"size", "invalid known selection")
    op = match[1]
    form = "postfix" if op in ("++", "--") else "simple" if op == "=" else "compound"
    return query, dict(**span, target=_point(raw, pos, pos + 4), declaration=_point(raw, decl, decl + 4),
                       operator=op, form=form, conditional=bool(actual), **result)


def _known():
    for typ in (*_WIDTHS, *_ALIASES):
        canonical, bits, lo, hi = _limits(typ)
        high = f"\tvar §size {typ} = {hi}\n"
        low = f"\tvar §size {typ} = {lo}\n"
        zero = f"\tvar §size {typ}\n"
        one = f"\t§size := {typ}(1)\n"
        for prefix, update, old, math in (
            (high, "size++", hi, hi + 1),
            (low, "size--", lo, lo - 1),
            (zero, "size += 3", 0, 3),
            (high, "size *= 2", hi, 2 * hi),
            (one, "size -= 1", 1, 0),
            (high, "size = size + 1", hi, hi + 1),
            (high, "size = 3", hi, 3),
            (f"\tconst step = 2\n\tvar §size {typ} = step\n", "size = size * size", 2, 4),
            (high + "\tsize++\n", "size += 2", lo, lo + 2),
            (high, "size = (size + 1) - 1", hi, lo - 1),
        ):
            yield _example(typ, prefix, update, result=_oracle(typ, [(old, math)]))
        yield _example("Pixel", f"\tvar §size Pixel = {hi}\n", "size += unit",
                       extra=f"type Pixel {typ}\ntype Tile = Pixel\nconst unit Tile = 2",
                       result=_oracle(typ, [(hi, hi + 2)]))
        wide, src = ("int64", -1) if lo == 0 else ("uint64", hi + 1)
        yield _example(typ, zero + f"\tvar amount {wide} = {src}\n", f"size = {typ}(amount)",
                       result=_oracle(typ, [(0, src)]), cast=True)
        param = f"§size {typ}"
        for update, a, b, rhs in (("size++", hi-2, hi, lambda x: x+1),
                                   ("size++", 1, 3, lambda x: x+1),
                                   ("size -= 3", lo, lo+3, lambda x: x-3),
                                   ("size = size - size", hi-5, hi, lambda x: 0),
                                   ("size *= 2", hi//2-2, hi//2+2, lambda x: x * 2)):
            yield _example(typ, "", update, inputs=[("size", a, b)], params=param,
                           result=_oracle(typ, [(i, rhs(i)) for i in range(a, b+1)]))
        yield _example(typ, "", "size += gain", params=f"§size, gain {typ}",
                       inputs=[("gain", 1, 3), ("size", hi-5, hi)],
                       result=_oracle(typ, [(a, a+b) for a, b in product(range(hi-5, hi+1), range(1, 4))]))
        for update, delta in (("size++", 1), ("size--", -1)):
            yield _example(typ, "", update, params=param, result=_full(typ, lo + delta, hi + delta))
        if lo < 0:
            yield _example(typ, low, "size /= -1", result=_oracle(typ, [(lo, -lo)]))
            yield _example(typ, low, "size %= -1", result=_oracle(typ, [(lo, 0)]))
    yield _example("uint64", "", "size += offset", params="§size, offset uint64",
                   result=_full("uint64", 0, 2**65 - 2))
    yield _example("int64", "", "size -= offset", params="§size, offset int64",
                   result=_full("int64", 1 - 2**64, 2**64 - 1))
    yield _example("uint8", "\tvar §size uint8\n", "size = uint8(amount)", params="amount uint64",
                   result=_full("uint8", 0, 2**64-1, before=(0, 0)), cast=True)
    yield _example("int8", "\tvar §size int8\n", "size = int8(amount)", params="amount int64",
                   inputs=[("amount", 126, 131)], cast=True, result=_oracle("int8", [(0, x) for x in range(126, 132)]))
    yield _example("byte", "\tvar §size byte = 255\n\tconst step uint8 = 1\n", "size += step",
                   result=_oracle("uint8", [(255, 256)]))
    yield _example("rune", "\tvar §size rune = 1\n\tconst step int32 = 2\n", "size -= step",
                   result=_oracle("int32", [(1, -1)]))
    yield _example("uint8", "\t{\n\tvar §size uint8 = 255\n", "size++", params="size uint8",
                   suffix="\t}\n", result=_oracle("uint8", [(255, 256)]))
    yield _example("int8", "\t{\n\t§size := size\n", "size++", params="size int8", inputs=[("size", 126, 127)],
                   suffix="\t}\n", result=_oracle("int8", [(126, 127), (127, 128)]))
    yield _example("int8", "\t{\n\tvar size int8 = -128\n\tsize++\n\t}\n", "size--", params="§size int8",
                   inputs=[("size", 4, 5)], result=_oracle("int8", [(4, 3), (5, 4)]))
    yield _example("uint16", "\tconst first = 0xF_F\n\tconst second = first * 2\n"
                   "\tvar offset uint16 = second\n\t§size := offset\n", "size += offset",
                   result=_oracle("uint16", [(510, 1020)]))
    yield _example("int16", "\tvar §size int16 = -11\n", "size /= 3", result=_oracle("int16", [(-11, -3)]))
    yield _example("int16", "\tvar §size int16 = -11\n", "size %= 3", result=_oracle("int16", [(-11, -2)]))
    yield _example("uint8", "\tvar §size uint8 = 255\n", "size = (size + 1) + size",
                   result=_oracle("uint8", [(255, 255)]))
    yield _example("int8", "\ttype Pixel = int8\n\tvar §size Pixel = -128\n", "size = -size",
                   result=_oracle("int8", [(-128, 128)]))
    yield _example("uint8", "\tvar §size uint8 = 0o377\n", "size += 0b1", result=_oracle("uint8", [(255, 256)]))


def _controls():
    pre = "\tvar §size uint8 = 250\n"
    for reason, setup, update in (
        ("unrepresentable", pre, "size += 256"),
        ("negative-unsigned", pre, "size += -1"),
        ("constant-conversion", pre, "size = uint8(256)"),
        ("constant-overflow", pre, "size = uint8(255) + 1"),
        ("typed-addend", pre, "size += uint16(1)"),
        ("incompatible", pre + "\tvar n uint16 = 1\n", "size = n"),
        ("different-defined-types", pre + "\ttype Level uint8\n\tconst one Level = 1\n", "size += one"),
        ("missing-target", "\tvar §other uint8\n", "size++"),
        ("const-target", "\tconst §size uint8 = 1\n", "size++"),
        ("native-inferred", "\t§size := 1\n", "size++"),
        ("native-conversion", pre, "size = uint8(int(size))"),
        ("bad-source", "\tvar §size uint8 = 256\n", "size++"),
        ("shadowed-type", "\ttype uint8 = int16\n" + pre, "size++"),
        ("same-scope", pre + "\tsize := uint8(3)\n", "size++"),
        ("unresolved-call", pre, "size += spacer()"),
        ("alias", pre + "\talternate := &size\n\t*alternate = 1\n", "size++"),
        ("effect", pre + "\tdraw()\n", "size++"),
        ("capture", pre + "\tfunc(){size++}()\n", "size++"),
        ("conditional", pre + "\tif size > 4 { size-- }\n", "size++"),
        ("loop", pre + "\tfor size > 4 { size-- }\n", "size++"),
        ("multiple", pre + "\tvar other uint8\n", "size, other = other, size"),
        ("zero-divisor", pre, "size /= 0"),
        ("shift", pre, "size <<= 1"),
        ("pointer", pre, "*(&size) = 2"),
        ("file-limit", pre + "\t//" + " " * 34_000 + "\n", "size++"),
        ("work-limit", pre + "\tsize++\n" * 80, "size++"),
        ("depth-limit", pre, "size = " + "(" * 32 + "size" + ")" * 32),
    ):
        yield _example("uint8", setup, update, boundary=reason)
    for ty in ("int", "uint", "uintptr", "float64", "bool"):
        yield _example(ty, f"\tvar §size {ty}\n", "size++", boundary="unsupported-type")
    yield _example("uint8", "", "size++", header="var §size uint8\n", boundary="package-binding")
    yield _example("uint8", pre, "size++", extra="type uint8 = int16", boundary="package-shadow")
    yield _example("uint8", pre, "size++", extra="type Ext = int16", policy="different-package",
                   boundary="uncertain-package")
    yield _example("int64", "", "size *= size", params="§size int64", boundary="wide-correlation")
    yield _example("uint8", "", "size /= count", params="§size, count uint8",
                   inputs=[("size", 5, 6), ("count", 0, 2)], boundary="possible-zero")
    for lower, upper in ((-1, 1), (10, 256), (10, 1), ("+1", 2), ("01", 2), ("-0", 1), ("1e1", 20),
                         ("1" * 200, 2)):
        yield _example("uint8", "", "size++", params="§size uint8", inputs=[("size", lower, upper)],
                       boundary="bounds")
    for policy in ("mapping", "duplicate", "foreign", "wrong-file", "target-as-parameter", "numeric",
                   "list", "empty", "partial"):
        yield _example("uint8", "", "size++", params="§size uint8", inputs=[("size", 250, 255)],
                       policy=policy, boundary="contract-or-selection")


def freeze():
    pairs = [*_known(), *_controls()]
    _check(len({digest(x) for x, _ in pairs}) == len(pairs), "duplicate input")
    questions, labels = [], []
    for i, (x, y) in enumerate(sorted(pairs, key=lambda p: digest(p[0])), 1):
        questions.append(dict(id=i, **x))
        labels.append(dict(id=i, **y))
    return questions, labels


def _old(view, q):
    if q["inputs"] is not None:
        return dict(outside=True)
    result = view.at(_FILE, **q["returned"], facts="state,constraints")["facts"]
    if "cast" in q:
        result["cast"] = view.at(_FILE, **q["cast"], facts="conversions")["facts"]["conversions"]
    return result


def _request(view, q):
    from jstring import Inspector
    from jstring.go_updates import GoUpdateContract, describe
    from jstring.structure import enclosing

    ev = view.evaluator
    at = lambda pos: ev.exact_node(_FILE, **pos)
    node = at(q["selection"])
    if not node:
        return dict(missing="selection")
    args = view._ensure_flow(), _FILE, node, view._unit(enclosing(node), "go")
    req = None
    if q["inputs"] is not None:
        policy = q["policy"]
        inputs = []
        for p in q["inputs"]:
            slot = at(dict(start=p["start"], end=p["end"]))
            if policy == "foreign":
                slot = Inspector(q["sources"]).evaluator.exact_node(_FILE, p["start"], p["end"])
            if policy == "target-as-parameter":
                slot = at(dict(start=node.start_byte, end=node.start_byte + 4))
            inputs.append((slot, int(p["lower"]) if policy == "numeric" else p["lower"], p["upper"]))
        if policy == "duplicate":
            inputs += inputs
        if policy == "empty":
            inputs.clear()
        req = GoUpdateContract("other.go" if policy == "wrong-file" else _FILE, node,
                               inputs if policy == "list" else tuple(inputs))
        if policy == "mapping":
            req = {"inputs": q["inputs"]}
    return describe(*args, contract=req)


def observe(queries, *, baseline=False, reverse=False):
    from jstring import Inspector

    _check(digest(queries) == digest(freeze()[0]), "input mismatch")
    engine = _engine()
    views, rows, ns = {}, [], [0, 0]
    first = perf_counter_ns()
    for q in reversed(queries) if reverse else queries:
        key = digest(q["sources"])
        if key not in views:
            views[key] = Inspector(q["sources"])
        row = dict(id=q["id"])
        for i, slot in enumerate(("fact", "repeat")):
            start = perf_counter_ns()
            try:
                data = (_old if baseline else _request)(views[key], q)
            except Exception as error:
                data = {"error": type(error).__name__}
            ns[i] += perf_counter_ns() - start
            row[slot] = json.loads(encode(data))
        rows.append(row)
    times = dict(wallNs=perf_counter_ns() - first, firstNs=ns[0], repeatNs=ns[1], snapshots=len(views))
    _check(_engine() == engine, "engine drift")
    return dict(engine=engine, baseline=baseline, inputs=digest(queries),
                rows=sorted(rows, key=lambda x: x["id"])), times


def _reference(y, fact, counts):
    if "boundary" in y or y["conditional"]:
        return "outside"
    state, bound = fact["state"], fact["constraints"]
    if bound["complete"] and (v := bound.get("interval")) and None not in v.values():
        extent = _bounds(v["lower"], v["upper"])
        counts["constraints-exact" if extent == y["stored"] else "constraints-differ"] += 1
    else:
        counts["constraints-unresolved"] += 1
    if "cast" in fact:
        conv = fact["cast"]
        if not conv["complete"]:
            counts["conversion-unresolved"] += 1
        else:
            output = conv["output"]
            runs = (_runs(map(int, output["values"])) if "values" in output else
                    [_bounds(s["lower"], s["upper"]) for s in output["intervals"]])
            ok = conv["preservation"] == y["preservation"] and runs == y["storedIntervals"]
            counts["conversion-exact" if ok else "conversion-differ"] += 1
    if not state["complete"]:
        return "unresolved"
    value = state.get("value")
    values = value if type(value) is list else [value]
    if not values or not all(type(v) is int for v in values):
        return "unresolved"
    return "exact" if _runs(values) == y["storedIntervals"] else "state-differs"


def _result(y, fact, sources):
    if fact["kind"] != "go-updates" or fact["line"] != y["line"] or fact["byteOffset"] != y["byteOffset"]:
        return "selection"
    if fact["complete"] is False:
        clear = (fact["reasons"] and all(type(r) is str and r for r in fact["reasons"])
                 and all(fact[k] is None for k in ("operator", "form", "storageType", "storageBits", "before",
                                                    "mathematical", "stored", "preservation", "target", "declaration"))
                 and fact["storedIntervals"] == fact["evidence"] == fact["assumptions"] == [])
        if not clear:
            return "uncleared"
        return "deferred" if "boundary" in y else "unresolved"
    if "boundary" in y:
        return "overclaim"
    if fact["complete"] is not True or fact["reasons"] or bool(fact["assumptions"]) != y["conditional"]:
        return "shape"
    for key in ("operator", "form", "target", "declaration", "storageType", "storageBits",
                "before", "mathematical", "stored", "storedIntervals", "preservation"):
        if encode(fact[key]) != encode(y[key]):
            return "wrong-" + key
    positions = []
    for point in fact["evidence"]:
        src = sources[point["file"]].encode()
        loc = point["byteOffset"]
        begin, end = loc["start"], loc["end"]
        if not 0 <= begin < end <= len(src) or _point(src, begin, end)["line"] != point["line"] or not point["role"]:
            return "bad-evidence"
        positions.append({key: point[key] for key in ("file", "line", "byteOffset")})
    if len(positions) > 64 or any(y[key] not in positions for key in ("target", "declaration")):
        return "missing-evidence"
    return "exact"


def score(labels, answers):
    inputs, expected = freeze()
    _check(digest(labels) == digest(expected) and digest(inputs) == answers["inputs"], "registration mismatch")
    _check([row["id"] for row in answers["rows"]] == [q["id"] for q in inputs], "row mismatch")
    outcomes, details, groups = Counter(), Counter(), Counter()
    misses = []
    for q, y, row in zip(inputs, labels, answers["rows"], strict=True):
        try:
            fact = row["fact"]
            if encode(fact) != encode(row["repeat"]):
                result = "unstable"
            elif "error" in fact or "missing" in fact:
                result = fact.get("error", "missing")
            elif answers["baseline"]:
                result = _reference(y, fact, details)
            else:
                result = _result(y, fact, q["sources"])
        except (ValueError, KeyError, TypeError, IndexError):
            result = "schema"
        outcomes[result] += 1
        groups[(y.get("boundary") or y["preservation"]) + "/" + result] += 1
        if result not in ("exact", "outside", "deferred"):
            misses.append([y["id"], result])
    return dict(outcomes=outcomes, groups=groups, reference=details, misses=misses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "observe", "score"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    root = args.directory

    def save(name, data):
        with (root / (name + ".json")).open("xb") as out:
            out.write(encode(data))
        return digest(data)

    def load(name):
        return json.loads((root / (name + ".json")).read_bytes())

    if args.stage == "freeze":
        root.mkdir(exist_ok=True)
        inputs, labels = freeze()
        result = dict(inputs=save("inputs", inputs), labels=save("labels", labels), total=len(inputs),
                      preservation=Counter(y.get("preservation", "control") for y in labels),
                      conditional=sum(y.get("conditional", False) for y in labels))
    elif args.stage == "observe":
        data, times = observe(load("inputs"), baseline=args.baseline, reverse=args.reverse)
        result = dict(engine=data["engine"], responses=save("responses", data), reverse=args.reverse, **times)
    else:
        report = score(load("labels"), load("responses"))
        result = dict(outcomes=report["outcomes"], reference=report["reference"], score=save("score", report))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
