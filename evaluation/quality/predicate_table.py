"""Register and replay finite predicate tables on handwritten shape predicates."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import prod
from pathlib import Path


_INPUTS = "f0dad6f4690062ac1ac72ab8969ed497e4ec3ad035bde6b0166dd45d1cd618fc"
_LABELS = "0deee53fb6f15e23cfc7ffad6721ab9eed5a96a6a238eee7057c40db0798a103"
_FILES = {"java": "java", "c": "c", "cpp": "cpp", "rust": "rs", "go": "go",
          "python": "py", "javascript": "js", "typescript": "ts", "tsx": "tsx", "arkts": "ets"}
_SCRIPT = {"javascript", "typescript", "tsx", "arkts"}
_TYPES = {"java": ("int", "boolean"), "c": ("int", "_Bool"), "cpp": ("int", "bool"),
          "rust": ("i32", "bool"), "go": ("int", "bool"), "python": ("int", "bool")}


def _position(before, piece):
    start = len(before.encode())
    return dict(line=1 + before.count("\n"), byteOffset=dict(start=start, end=start + len(piece.encode())))


def _source(lang, signature, expr, variant):
    """Render only the source. Mark parameter, function and body spans as we write."""
    prefix = "# 图\n" if lang == "python" else "// 图\n"
    if lang == "java":
        prefix += "final class Tile {\n  "
        head, body, tail = "static boolean inside(", ") { return ", "; }"
    elif lang in ("c", "cpp"):
        ret = "int" if variant == "int-result" else _TYPES[lang][1]
        head, body, tail = f"{ret} inside(", ") { return ", "; }"
    elif lang == "rust":
        head, body, tail = "fn inside(", ") -> bool { ", " }"
        if variant == "return":
            body += "return "
            tail = "; }"
    elif lang == "go":
        prefix += "package shapes\n"
        head, body, tail = "func inside(", ") bool { return ", " }"
    elif lang == "python":
        head, body, tail = "def inside(", ") -> bool:\n    return ", ""
    else:
        head = "function inside("
        body = ") { return " if lang == "javascript" else "): boolean { return "
        tail = "; }"
    if variant == "macro":
        prefix += "#define ACTIVE 1\n"
    if variant == "oversize":
        prefix += ("#" if lang == "python" else "//") + " " * 16384 + "\n"
    declarations = []
    for i, sort in enumerate(signature):
        kind = _TYPES.get(lang, ("number", "boolean"))[sort == "b"]
        key = "xyzwv"[i]
        if i:
            head += ", "
        if variant == "duplicate" and i == 1:
            key = "x"
        if variant == "type":
            kind = {"c": "unsigned", "cpp": "long", "java": "long", "rust": "u32", "go": "uint",
                    "python": "float"}.get(lang, "string")
        if lang in ("java", "c", "cpp"):
            head += ("final " if variant == "final" else "") + kind + " "
        declarations.append(_position(prefix + head, key))
        head += key
        if lang == "go":
            if variant != "grouped" or i:
                head += " " + kind
        elif lang in {"rust", "python", "typescript", "tsx", "arkts"} and variant != "untyped":
            head += ": " + kind
        if variant == "default":
            head += " = 1"
    before = head + body
    function = before + expr + tail
    source = prefix + function + ("\n}" if lang == "java" else "") + "\n"
    return source, _position(prefix, function), _position(prefix + before, expr), declarations


def _point(box, index):
    # The last coordinate varies fastest. Recover one point independently
    # from its mixed-radix index, without inspecting the candidate's table.
    out = []
    for low, high in reversed(box):
        index, digit = divmod(index, high - low + 1)
        out.append(low + digit)
    assert index == 0
    return tuple(reversed(out))


def _case(lang, name, signature, expr, box, accepted=None, *, variant=""):
    source, site, test, symbols = _source(lang, signature, expr, variant)
    q = dict(id=lang + "/" + name, language=lang, file="Tile." + _FILES[lang], source=source,
             site=site["byteOffset"], expression=test["byteOffset"], intervals=[list(p) for p in box])
    if accepted is None:
        return q, dict(**site, status="unknown", verdict="unknown", inputs=None, counts=None, parameters=[],
                       trueBits=None, falseBits=None, trueWitness=None, falseWitness=None)
    n = prod(b - a + 1 for a, b in box)
    points = [_point(box, i) for i in range(n)]
    assert 1 <= n <= 256 and len(signature) == len(box) and points == sorted(set(points))
    yes = set(points) if accepted == "all" else set(accepted)
    no = set(points) - yes
    assert yes.issubset(points)
    parameters = [dict(index=i, declaration=symbols[i], sort="boolean" if k == "b" else "integer",
                       interval=list(box[i])) for i, k in enumerate(signature)]
    return q, dict(**site, status="exact",
                   verdict="mixed" if yes and no else "always-true" if yes else "always-false",
                   inputs=n, counts=dict(true=len(yes), false=len(no)), parameters=parameters,
                   trueBits="".join("1" if p in yes else "0" for p in points),
                   falseBits="".join("1" if p in no else "0" for p in points),
                   trueWitness=list(min(yes)) if yes else None, falseWitness=list(min(no)) if no else None)


def _cases(lang):
    def make(*args, **kwargs):
        return _case(lang, *args, **kwargs)

    eq, ne = ("===", "!==") if lang in _SCRIPT else ("==", "!=")
    both, either, neg = ("and", "or", "not ") if lang == "python" else ("&&", "||", "!")
    cap = 32767 if lang in {"c", "cpp"} else 2147483647
    small = [(-2, 2)]
    two = [(-2, 1)] * 2
    below = {(-2, -1), (-2, 0), (-2, 1), (-1, 0), (-1, 1), (0, 1)}
    yield make("band", "i", f"x >= -1 {both} x < 2", [(-3, 3)], {(-1,), (0,), (1,)})
    yield make("tie", "ii", f"x {eq} y", two, {(-2, -2), (-1, -1), (0, 0), (1, 1)})
    yield make("order", "ii", f"x <= y {either} x > y", two, "all")
    yield make("empty", "ii", f"x < y {both} y <= x", two, set())
    yield make("above", "ii", f"{neg}(x < y) {both} x {ne} y", two, {(b, a) for a, b in below})
    yield make("disk", "ii", "x * x + y * y <= 2 * 2", small * 2,
               {(-2, 0), (2, 0), (0, 2), (0, -2)} | {(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)})
    yield make("sum", "iii", f"x + y {eq} z {both} x >= 0 {both} y >= 0", [(-1, 2), (-1, 2), (0, 3)],
               {(0, 0, 0), (0, 1, 1), (0, 2, 2), (1, 0, 1), (1, 1, 2), (1, 2, 3), (2, 0, 2), (2, 1, 3)})
    yield make("four", "iiii", f"x < y {both} z > w", two * 2,
               {(a, b, d, c) for a, b in below for c, d in below})
    yield make("shift", "i", "-x + 1 <= x", small, {(1,), (2,)})
    yield make("cancel", "i", f"x - x {eq} 0", [(-128, 127)], "all")
    yield make("skip-or", "i", f"x {eq} {cap} {either} x + 1 > x", [(cap - 1, cap)], "all")
    yield make("skip-and", "i", f"x {ne} {cap} {both} x + 1 <= {cap}", [(cap - 1, cap)], {(cap - 1,)})
    yield make("lower", "i", "x < 0", [(-cap, -cap)], "all")
    yield make("sole", "i", "x > 0", [(0, 0)], set())
    yield make("same-side", "ii", f"(x < 0) {eq} (y < 0)", two,
               {(i, j) for group in ((-2, -1), (0, 1)) for i in group for j in group})
    absolute = {"go": "x < 0 && -x == y || x >= 0 && x == y",
                "python": "(-x if x < 0 else x) == y",
                "rust": "(if x < 0 { -x } else { x }) == y"}.get(lang, f"(x < 0 ? -x : x) {eq} y")
    yield make("mirror", "ii", absolute, [(-2, 2), (0, 2)], {(-2, 2), (-1, 1), (0, 0), (1, 1), (2, 2)})
    choose = {"go": "y && x > 1 || !y && x < -1", "python": "x > 1 if y else x < -1",
              "rust": "if y { x > 1 } else { x < -1 }",
              "javascript": "y !== 0 ? x > 1 : x < -1"}.get(lang, "y ? x > 1 : x < -1")
    yield make("choice", "ii" if lang == "javascript" else "ib", choose, [(-2, 2), (0, 1)], {(-2, 0), (2, 1)})
    if lang != "javascript":
        yield make("toggle", "bb", f"x {ne} y", [(0, 1)] * 2, {(0, 1), (1, 0)})
        yield make("only-on", "b", f"{neg}x", [(1, 1)], set())
        yield make("bad-bool", "b", f"{neg}x", [(0, 2)])
        yield make("wide-type", "i", "x < 2", small, variant="type")
    if lang != "c":
        literal = "True" if lang == "python" else "true"
        yield make("literal", "i", f"x < 0 {either} {literal}", small, "all")
    if lang in _SCRIPT:
        yield make("same-number", "i", "x == 1", small, {(1,)})
    if lang in {"c", "cpp"}:
        yield make("zero", "i", "!x", small, {(0,)})
        yield make("macro", "i", "x < 2", small, variant="macro")
        yield make("wide-input", "i", "x < 2", [(32768, 32768)])
    if lang == "c":
        yield make("indicator", "i", "x <= -1", small, {(-2,), (-1,)}, variant="int-result")
    if lang == "rust":
        yield make("explicit", "i", "x >= 1", small, {(1,), (2,)}, variant="return")
    if lang == "go":
        yield make("grouped", "ii", "x < y", two, below, variant="grouped")
    if lang == "java":
        yield make("final", "i", "x >= 1", small, {(1,), (2,)}, variant="final")
    if lang == "python":
        yield make("chain", "ii", "-2 < x <= y < 1", two, {(-1, -1), (-1, 0), (0, 0)})
        yield make("untyped", "i", "x > 1", small, {(2,)}, variant="untyped")
    if lang in _SCRIPT | {"python"}:
        yield make("default-argument", "i", "x < 2", small, variant="default")
    # Refuse even when the skipped syntax itself would have no effect.
    yield make("skipped-call", "i", f"x {eq} x {either} inside(x)", small)
    yield make("open", "i", "x < margin", small)
    yield make("cross-sort", "i", f"x {eq} (x < 1)", small)
    yield make("plain-number", "i", "x + 1", small)
    yield make("float", "i", "x < 1.5", small)
    yield make("division", "i", "x / 2 < 1", small)
    yield make("overflow", "i", f"x < {cap} {either} x + 1 > x", [(cap - 1, cap)])
    yield make("too-many", "i", "x < 0", [(0, 256)])
    yield make("reversed", "i", "x < 0", [(1, -1)])
    yield make("arity", "ii", "x < y", small)
    yield make("duplicate", "ii", "x < 1", small * 2, variant="duplicate")
    yield make("depth", "i", "(" * 36 + "x < 0" + ")" * 36, small)
    if lang in {"python", "java"}:
        yield make("bytes", "i", "x < 2", small, variant="oversize")


def _encode(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _hash(data):
    return sha256(_encode(data)).hexdigest()


def register():
    pairs = [p for lang in _FILES for p in _cases(lang)]
    queries = [q for q, _ in pairs]
    labels = {q["id"]: label for q, label in pairs}
    keys = {_hash((q["file"], q["source"], q["site"], q["intervals"])) for q in queries}
    if len(keys) != len(queries) or len(queries) != len(labels):
        raise ValueError("duplicate input")
    digests = _hash(queries), _hash(labels)
    if digests != (_INPUTS, _LABELS):
        raise ValueError(f"changed registration {digests}")
    inventory = dict(inputs=_INPUTS, labels=_LABELS, cases=len(pairs),
                     verdicts=dict(Counter(l["verdict"] for l in labels.values())),
                     points=sum(l["inputs"] or 0 for l in labels.values()),
                     positive=sum((l["counts"] or {"true": 0})["true"] for l in labels.values()),
                     languages={k: dict(Counter(l["verdict"] for q, l in pairs if q["language"] == k))
                                for k in _FILES})
    return dict(inventory=inventory, queries=queries, labels=labels)


def _read(view, q, mode):
    file, site = q["file"], q["site"]
    contract = dict(intervals=q["intervals"])
    if mode == "old":
        at_function = view.at(file, **site, facts="syntax,value,guards,int_summaries")
        at_expression = view.at(file, **q["expression"], facts="truth,declared_truth")
        summary = (view.assess(file, **site, fact="int_summaries", contract=contract)
                   if q["language"] == "java" else None)
        return dict(function=at_function, expression=at_expression, summary=summary)
    if mode == "public":
        return view.assess(file, **site, fact="predicate_table", contract=contract)["facts"]["predicate_table"]
    from jstring.predicate_table import PredicateContract, describe

    ev = view.evaluator
    node = ev.exact_node(file, **site)
    requirement = PredicateContract(file, node, tuple(tuple(p) for p in q["intervals"]))
    return describe(view._ensure_flow(), file, node, view._unit(node, ev.language_of(file)), contract=requirement)


def _baseline(reply, q, counts):
    function, expression = reply["function"], reply["expression"]
    positioned = function.get("byteOffset") == q["site"] and expression.get("byteOffset") == q["expression"]
    counts["functionAligned"] += function.get("byteOffset") == q["site"]
    counts["expressionAligned"] += expression.get("byteOffset") == q["expression"]
    reports = [*function["facts"].values(), *expression["facts"].values()]
    if reply["summary"] is not None:
        reports.append(reply["summary"]["facts"]["int_summaries"])
    counts["table"] += any("trueBits" in r and "falseBits" in r for r in reports)
    for key, record in expression["facts"].items():
        counts[key + "Complete"] += record.get("complete") is True
    return positioned


def _score(answer, label, counts):
    guard = label["status"] == "unknown"
    ok = (answer.get("kind") == "predicate-table" and answer.get("complete") is (not guard)
          and bool(answer.get("reasons")) == guard and bool(answer.get("assumptions")) != guard
          and all(k in answer and _encode(answer[k]) == _encode(v) for k, v in label.items()))
    if guard:
        counts["protected" if ok else "guardError"] += 1
    elif answer.get("complete") is not True:
        counts["unresolved"] += 1
    else:
        correct = all(answer.get(key) == label[key] for key in ("trueBits", "falseBits"))
        counts["exact" if ok else "evidenceError" if correct else "wrongTable"] += 1
        if correct:
            counts["coveredPoints"] += label["inputs"]
    return ok


def replay(data, mode, reverse=False):
    from jstring.inspection import Inspector

    counts, cases = Counter(), {}
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        view = Inspector({q["file"]: q["source"]})
        answer = _read(view, q, mode)
        label = data["labels"][q["id"]]
        ok = _baseline(answer, q, counts) if mode == "old" else _score(answer, label, counts)
        if _read(view, q, mode) != answer:
            counts["repeatChanged"] += 1
            ok = False
        cases[q["id"]] = dict(ok=ok, response=answer)
    return dict(inventory=data["inventory"], counts=dict(counts), digest=_hash(cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    ledger = register()
    report = ledger if args.mode == "freeze" else replay(ledger, args.mode, args.reverse)
    raw = _encode(report)
    with args.output.open("xb") as out:
        out.write(raw)
    print(json.dumps({k: v for k, v in report.items() if k in {"inventory", "counts", "digest"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != raw:
        raise SystemExit("full response differs")
    if any(not row["ok"] for row in report.get("cases", {}).values()):
        raise SystemExit("review recorded discrepancies")


if __name__ == "__main__":
    main()
