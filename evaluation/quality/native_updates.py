"""Signed integer reference arithmetic for inert C11 and C++17 counter updates."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


INPUTS = "b9526cf8d7835cff8f7ff7168213dba756429391d47cf8f3f3fb0d975177d7bb"
LABELS = "7d3fe13d2428574561b5071d91728b770b54c63f817eddf2b3b896c1dfaa8dc0"
_PROFILES = (("i16-l32-ll64", 16, 32), ("i32-l32-ll64", 32, 32), ("i32-l64-ll64", 32, 64))
_U8, _U16, _UINT, _ULONG, _U64 = ("unsigned char", "unsigned short", "unsigned int",
                                "unsigned long", "unsigned long long")
_BOUNDS = ("before", "mathematical", "operation", "stored", "expressionValue")
_FORMS = {
    "post+": ("score++", "postfix", "++", 1), "post-": ("score--", "postfix", "--", -1),
    "pre+": ("++score", "prefix", "++", 1), "pre-": ("--score", "prefix", "--", -1),
    "add": ("score += {}", "compound", "+=", 1), "sub": ("score -= {}", "compound", "-=", -1),
    "plain": ("score = score + {}", "simple", "=", 1), "back": ("score = {} + score", "simple", "=", 1),
    "plain-": ("score = score - {}", "simple", "=", -1),
}


def _bounds(lo, hi):
    return dict(lower=str(lo), upper=str(hi))


def _segments(values):
    result = []
    for v in sorted(set(values)):
        if result and result[-1][1] + 1 == v:
            result[-1][1] = v
        else:
            result.append([v, v])
    return [_bounds(*s) for s in result]


def _match(xs):
    flags = set(xs)
    return "some" if len(flags) == 2 else "all" if True in flags else "none"


def _represent(value, typ, bits):
    if typ.startswith("unsigned"):
        return value & ((1 << bits) - 1)
    if -(1 << (bits - 1)) <= value < 1 << (bits - 1):
        return value
    return None


def _oracle(storage, bits, common, width, xs, ys, sign, postfix):
    """Exhaust small declared domains using bit masks on each operand separately."""
    rows = []
    for x, y in product(xs, ys):
        a, b = _represent(x, common, width), _represent(y, common, width)
        if a is None or b is None:
            raise ValueError("incorrect hand-labelled common type")
        value = _represent(a + sign * b, common, width)
        if value is None:
            return None, "signed-arithmetic"
        stored = _represent(value, storage, bits)
        if stored is None:
            return None, "signed-conversion"
        rows.append((x, x + sign * y, value, stored, x if postfix else stored))
    if not 0 < len(rows) <= 1024:
        raise ValueError("expected a bounded Cartesian product")
    columns = list(zip(*rows, strict=True))
    facts = {name: _bounds(min(col), max(col)) for name, col in zip(_BOUNDS, columns, strict=True)}
    facts["storedIntervals"] = _segments(columns[3])
    for field, left, right in (("preservation", 1, 3), ("arithmeticPreservation", 1, 2),
                               ("storagePreservation", 2, 3)):
        facts[field] = _match(row[left] == row[right] for row in rows)
    return facts, "enumerated"


def _full_unsigned(bits):
    """For x in [0,2**bits-1], ++ is one permutation with one exceptional endpoint."""
    n = 1 << bits
    all_values = _bounds(0, n - 1)
    return dict(before=all_values, mathematical=_bounds(1, n), operation=all_values, stored=all_values,
                expressionValue=all_values, storedIntervals=[all_values], preservation="some",
                arithmeticPreservation="some", storagePreservation="all")


def _location(text, token):
    start = text.encode().index(token.encode())
    return dict(start=start, end=start + len(token.encode()))


def _question(ext, model, tag, head, expr, end, bounds):
    prefix = ("// 排练\n" if ext == "cpp" else "/* 计分 */\n") + head
    source = prefix + expr + end + "\n"
    site = dict(start=len(prefix.encode()), end=len((prefix + expr).encode()))
    inputs = [dict(_location(prefix, key), **_bounds(lo, hi)) for key, (lo, hi) in bounds.items()]
    return dict(key=f"{ext}/{model}/{tag}", file="Stage." + ext, source=source, site=site,
                contract=dict(model=model, inputs=inputs))


def _examples(ext, model, int_bits, long_bits):
    def case(tag, storage, bits, promoted, common, width, xs, form="post+", literal="1", ys=(1,),
             *, body="", params=None, bounds=None, returning=False, full=False):
        template, style, op, sign = _FORMS[form]
        expr = template.format(literal)
        if params is None:
            params = storage + " score"
        if bounds is None:
            bounds = {"score": (min(xs), max(xs))}
        header = (storage if returning else "void") + " advance(" + params + ") { "
        q = _question(ext, model, tag, header + body + ("return " if returning else ""), expr, "; }", bounds)
        if full:
            expected, basis = _full_unsigned(bits), "permutation"
        else:
            expected, basis = _oracle(storage, bits, common, width, xs, ys, sign, style == "postfix")
        if expected:
            expected.update(storageType=storage, storageBits=bits, promotedType=promoted,
                            commonType=common, form=style, operator=op, model=model)
            for key, span in (("target", _location(expr, "score")), ("declaration", _location(q["source"], "score"))):
                if key == "target":
                    span = {k: v + q["site"]["start"] for k, v in span.items()}
                expected[key] = dict(file=q["file"], byteOffset=span, line=2)
        return q, dict(key=q["key"], basis=basis, expected=expected)

    small = (_U8, 8, "int", "int", int_bits)
    for form in ("post+", "pre+", "post-", "pre-", "plain", "back", "plain-"):
        yield case("byte-" + form, *small, range(256), form, bounds={}, returning=form.startswith("pre"))
    yield case("top", *small, (254, 255), "add", "2", (2,))
    yield case("partial", *small, range(250, 256), "add", "4", (4,))
    yield case("negative-step", *small, range(7), "add", "-3", (-3,))
    yield case("nonzero", *small, range(33, 77), "sub", "9", (9,))
    yield case("large-step", *small, range(2, 4), "add", "32767", (32767,))
    yield case("two-parameters", *small, range(252, 256), "add", "step", range(-2, 8),
               params="unsigned char score, int step", bounds={"step": (-2, 7), "score": (252, 255)})
    yield case("unsigned-subtract", _U8, 8, "int", _UINT, int_bits, range(3), "sub", "4U", (4,))
    yield case("signed-byte", "signed char", 8, "int", "int", int_bits, range(-128, 127))
    yield case("bad-byte", "signed char", 8, "int", "int", int_bits, range(-128, 128), "pre-", bounds={})
    short_op = _UINT if int_bits == 16 else "int"
    yield case("short-model", _U16, 16, short_op, short_op, int_bits, range(65530, 65536))
    yield case("bad-short", "short", 16, "int", "int", int_bits, range(32760, 32768))
    yield case("int-model", "int", int_bits, "int", "int", int_bits, range(32755, 32766), "add", "7", (7,))
    yield case("signed-with-unsigned", "int", int_bits, "int", _UINT, int_bits,
               range(-8, -1), "add", "9U", (9,))
    yield case("bad-assignment", "int", int_bits, "int", _UINT, int_bits,
               range(-8, -1), "add", "1U")
    yield case("unsigned-cancel", _UINT, int_bits, _UINT, _UINT, int_bits, range(1, 7), "add", "-1", (-1,))
    mixed = "long" if long_bits > int_bits else _ULONG
    yield case("long-mixed", _UINT, int_bits, _UINT, mixed, long_bits, range(4), "add", "-1L", (-1,))
    for storage, bits in ((_UINT, int_bits), (_ULONG, long_bits), (_U64, 64)):
        yield case("full-" + storage.replace(" ", "-"), storage, bits, storage, storage, bits,
                   (), bounds={}, full=True)
    if model != "i32-l32-ll64":
        return
    for tag, source, before in (
            ("direct", "unsigned char score = 255; ", 255),
            ("prior-store", "unsigned char score = 511; ", 255),
            ("initial-assignment", "unsigned char score; score = 148; ", 148),
            ("constant-copy", "const int seed = 237; const int end = seed + 18; unsigned char score = end; ", 255),
            ("prior-update", "unsigned char score = 253; score += 2; ", 255),
            ("previous-wrap", "unsigned char score = 254; score += 4; ", 2),
            ("independent", "int a = 19; unsigned char score = a; a = 300; ", 19)):
        yield case(tag, *small, (before,), params="void", bounds={}, body=source)
    yield case("unsigned-right-limit", _U8, 8, "int", _UINT, 32, (4,), "add", "4294967295U", (4294967295,))
    yield case("unsigned-largest", _U64, 64, _U64, _U64, 64, (2 ** 64 - 1,), "pre+", params="void",
               bounds={}, body="unsigned long long score = 18446744073709551615ULL; ")
    yield case("from-parameter", *small, range(245, 256), "add", "offset", (5,), params="int raw",
               bounds={"raw": (245, 255)}, body="const int offset=5; unsigned char score = raw; ")
    yield case("reset", *small, (17,), params="unsigned char score", bounds={}, body="score = 17; ")


def _guards(ext):
    head = "void advance(unsigned char score) { "
    for name, prefix, expr, tail in (
            ("shadow", head + "{ unsigned char score=11; ", "score++", "; } }"),
            ("address", head + "unsigned char *p=&score; ", "score++", "; }"),
            ("indirect", head + "unsigned char *p=&score; ", "(*p)++", "; }"),
            ("repeated", head, "score += score++", "; }"),
            ("two-writes", head, "score = ++score + 1", "; }"),
            ("later-write", head, "score += (score = 4)", "; }"),
            ("correlation", head + "unsigned char copy=score; ", "score += copy", "; }"),
            ("conditional", head + "if (score) ", "score++", "; }"),
            ("multiply", head, "score *= 2", "; }"),
            ("partial-update", head + "score = ", "score + 1", "; }"),
            ("inner", head + "int previous = ", "score++", "; }"),
            ("operand", head, "score", "++; }"),
            ("cast", head, "score += (unsigned) 2", "; }"),
            ("nested-read", head, "score += (score, 1)", "; }"),
            ("array", "void advance(unsigned char score[4]) { ", "score[0]++", "; }"),
            ("qualifier", "void advance(volatile unsigned score) { ", "score++", "; }"),
            ("const", "void advance(const int score) { ", "score++", "; }"),
            ("char", "void advance(char score) { ", "score++", "; }"),
            ("uninitialized", "void advance(void) { int score; ", "score++", "; }"),
            ("octal", "void advance(void) { int score = 011; ", "score++", "; }"),
            ("macro", "#define STEP 2\n" + head, "score += STEP", "; }"),
            ("token-paste", head, "score += 1\\\n2", "; }"),
            ("size", "/*" + " " * 16400 + "*/\n" + head, "score++", "; }"),
            ("nesting", head, "score += " + "(" * 20 + "1" + ")" * 20, "; }"),
            ("statement-count", head + "score = 5; " * 70, "score++", "; }")):
        q = _question(ext, "i32-l32-ll64", "protect-" + name, prefix, expr, tail, {})
        yield q, dict(key=q["key"], basis="scope", expected=None)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def freeze():
    queries, labels = [], []
    for ext in ("c", "cpp"):
        rounds = [*(_examples(ext, *profile) for profile in _PROFILES), _guards(ext)]
        for group in rounds:
            for q, label in group:
                queries.append(q)
                labels.append(label)
    if len({encode([q[k] for k in ("file", "source", "site", "contract")]) for q in queries}) != len(queries):
        raise ValueError("duplicate native query")
    if digest(queries) != INPUTS or digest(labels) != LABELS:
        raise ValueError("registration changed")
    return queries, labels


def inventory(queries, labels):
    return dict(inputs=digest(queries), labels=digest(labels), queries=len(queries),
                files=len({(q["file"], q["source"]) for q in queries}),
                basis=Counter(row["basis"] for row in labels),
                expected=Counter((row["expected"] or {}).get("preservation", "unknown") for row in labels))


def prepare(view, q):
    from jstring.native_updates import NativeUpdateContract, describe
    from jstring.structure import enclosing
    ev, file, spec = view.evaluator, q["file"], q["contract"]

    def point(site):
        return ev.exact_node(file, site["start"], site["end"])

    node = point(q["site"])
    if node is None:
        raise ValueError("missing update selection")
    inputs = tuple((point(r), r["lower"], r["upper"]) for r in spec["inputs"])
    request = NativeUpdateContract(file, node, spec["model"], inputs)
    unit = view._unit(enclosing(node), ev.language_of(file))
    return describe, (view._ensure_flow(), file, node, unit), request


def _read(view, q, mode):
    if mode == "old":
        return view.at(q["file"], **q["site"], facts="value,state,promotions,conversions")["facts"]
    if mode == "public":
        response = view.assess(q["file"], **q["site"], fact="native_updates", contract=q["contract"])
        return response["facts"]["native_updates"]
    if mode == "typed":
        describe, args, request = prepare(view, q)
        return describe(*args, contract=request)
    raise ValueError("unrecognized native update mode")


def grade(expected, answer):
    if expected is None:
        if (answer.get("complete") is False and answer.get("reasons") and not answer.get("assumptions")
                and all(answer.get(k) is None for k in (*_BOUNDS, "target", "preservation", "declaration"))
                and not answer.get("storedIntervals")):
            return "protected"
        return "overclaim"
    if answer.get("complete") is not True:
        return "missed"
    if answer.get("kind") != "native-updates" or not answer.get("assumptions") or answer.get("reasons") != []:
        return "invalid"
    if encode({k: answer.get(k) for k in expected}) == encode(expected):
        return "conditional"
    if answer.get("preservation") != expected["preservation"]:
        return "different"
    return "invalid-evidence"


def run(mode, *, reverse=False):
    from jstring import Inspector

    queries, labels = freeze()
    rows, totals, old, by_basis = [], Counter(), Counter(), {}
    for i in (reversed(range(len(queries))) if reverse else range(len(queries))):
        q, label = queries[i], labels[i]
        result = {}
        try:
            view = Inspector({q["file"]: q["source"]})
            ev = view.evaluator
            if ev.exact_node(q["file"], **q["site"]) is None:
                verdict = "syntax" if ev.source_error(q["file"]) else "missing"
            else:
                result = _read(view, q, mode)
                if encode(result) != encode(_read(view, q, mode)):
                    verdict = "unstable"
                elif mode == "old":
                    old.update(key for key, v in result.items() if v.get("complete"))
                    verdict = ("joint" if any(all(k in v for k in (*_BOUNDS, "preservation"))
                                              for v in result.values() if v.get("complete")) else "no-joint")
                else:
                    verdict = grade(label["expected"], result)
        except Exception as exc:
            result = dict(error=type(exc).__name__)
            verdict = "error"
        totals[verdict] += 1
        by_basis.setdefault(label["basis"], Counter())[verdict] += 1
        rows.append(dict(key=q["key"], grade=verdict, answer=result))
    if reverse:
        rows.reverse()
    return dict(inventory=inventory(queries, labels), totals=totals, oldComplete=old, byBasis=by_basis,
                rows=rows, rowsSha256=digest(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    p.add_argument("output", type=Path)
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--verify", type=Path)
    args = p.parse_args()
    if args.mode == "freeze":
        queries, labels = freeze()
        result = dict(inputs=queries, labels=labels, inventory=inventory(queries, labels))
    else:
        result = run(args.mode, reverse=args.reverse)
    data = encode(result)
    with args.output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({k: v for k, v in result.items() if k not in {"inputs", "labels", "rows"}}, sort_keys=True))
    if args.verify and data != args.verify.read_bytes():
        raise ValueError("different responses")


if __name__ == "__main__":
    main()
