"""Frozen mathematical loop fixtures. No source fragment is ever executed."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
import operator
from pathlib import Path
from time import perf_counter_ns

_COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
            "==": operator.eq, "!=": operator.ne}
_SWAP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
_PROOFS = {"bounded": {"false-guard", "descending-rank", "single-transition", "exact-hit"},
           "persistent": {"fixed-guard", "outward-invariant", "residue-invariant"}}
_SIZES = {"python-while": 150, "java-while": 150, "java-for": 150,
          "constant": 12, "width": 12, "protected": 30}


def _oracle(op, offset, step, lang):
    """Classify by sign and congruence, with a separate finite witness check."""
    test = _COMPARE[op]
    if not test(offset, 0):
        finite = True
    elif step == 0:
        finite = False
    elif op == "!=":
        finite = offset * step < 0 and abs(offset) % abs(step) == 0
    else:
        finite = op == "==" or (step > 0 and op in {"<", "<="}) or (step < 0 and op in {">", ">="})
    # Small grid only: the farthest inclusive boundary is four unit steps
    # away. A finite prefix is never used as a proof of persistence.
    if finite != any(not test(offset + k * step, 0) for k in range(5)):
        raise ValueError("inconsistent finite witness")
    if finite:
        return "bounded"
    return "persistent" if lang == "py" or step == 0 else "unknown"


def _grid():
    for op, offset, step in product(_COMPARE, (-3, -1, 0, 1, 3), (-2, -1, 0, 1, 2)):
        update = {-2: "row-=2", -1: "--row", 0: "row+=0", 1: "row++", 2: "row+=2"}[step]
        yield ("python-while", "py", f"row={offset}\n@while row {op} 0:\n    row+={step}",
               _oracle(op, offset, step, "py"))
        yield ("java-while", "java", f"int row={offset+3}; @while(row {op} 3){{row=row+({step});}}",
               _oracle(op, offset, step, "java"))
        yield ("java-for", "java", f"@for(int row={offset-3}; -3 {_SWAP[op]} row; {update}){{}}",
               _oracle(op, offset, step, "java"))


_CONSTANT = (
    ("py", "@while True:\n    pass", "persistent"),
    ("py", "@while False:\n    pass", "bounded"),
    ("py", "@while 2<3:\n    pass", "persistent"),
    ("py", "@while -1>1:\n    pass", "bounded"),
    ("py", "row=3\n@while row==3:\n    pass", "persistent"),
    ("py", "row=3\n@while row!=3:\n    pass", "bounded"),
    ("java", "@while(true){}", "persistent"),
    ("java", "@while(false){}", "bounded"),
    ("java", "@for(;;){}", "persistent"),
    ("java", "@while(2>3){}", "bounded"),
    ("java", "int row=2; @while(row<3){}", "persistent"),
    ("java", "int row=2; @while(row>=3){}", "bounded"),
)
_WIDTH = (
    ("java", "int row=2147483646; @while(row<2147483647){row++;}", "bounded"),
    ("java", "int row=2147483646; @while(row<2147483647){row+=2;}", "unknown"),
    ("java", "int row=2147483647; @while(row<=2147483647){row++;}", "unknown"),
    ("java", "int row=2147483647; @while(row<2147483647){row++;}", "bounded"),
    ("java", "int row=-2147483647; @while(row>=-2147483647){row--;}", "bounded"),
    ("java", "int row=-2147483647; @while(row>=-2147483647){row-=2;}", "unknown"),
    ("java", "int row=2147483647; @while(row==2147483647){++row;}", "unknown"),
    ("java", "int row=-2147483647; @while(row!=2147483647){row+=2;}", "bounded"),
    ("java", "int row=-2147483647; @while(row!=2147483646){row+=2;}", "unknown"),
    ("py", "row=0\n@while row<9007199254740991:\n    row+=1", "bounded"),
    ("py", "row=0\n@while row!=9007199254740991:\n    row+=2", "persistent"),
    ("py", "row=0\n@while row>=-9007199254740991:\n    row-=2", "bounded"),
)
_PROTECTED = {
    "py": (
        "row=start\n@while row<3:\n    row+=1",
        "row=0\n@while row<limit:\n    row+=1",
        "row=0\n@while row<3:\n    row+=step",
        "@while wide:\n    pass",
        "@while ready():\n    pass",
        "row=0\n@while row<3:\n    draw()\n    row+=1",
        "@while True:\n    break",
        "@while True:\n    continue",
        "@while True:\n    return",
        "row=0\n@while row<3:\n    if wide: row+=1",
        "@while True:\n    while wide: pass",
        "row=0\n@while row<3:\n    row=2",
        "row=0.5\n@while row<3:\n    row+=1",
        "@for row in cells:\n    pass",
        "@while True:\n    try: draw()\n    except: break",
    ),
    "java": (
        "Integer row=0; @while(row<3){row++;}",
        "short row=0; @while(row<3){row++;}",
        "long row=0; @while(row<3){row++;}",
        "int row=start; @while(row<3){row++;}",
        "@while(ready()){}",
        "int row=0; @while(row<3){draw();row++;}",
        "@while(true){break;}",
        "@while(true){continue;}",
        "@while(true){return;}",
        "int row=0; @while(row<3){if(wide)row++;}",
        "int row=0; @while(row<3){row++;row++;}",
        "int row=0; @while(row<3){start++;}",
        "int row=0; @do{row++;}while(row<3);",
        "@for(int row:cells){}",
        "@while(true){try{draw();}catch(Exception e){break;}}",
    ),
}


def fixtures():
    yield from _grid()
    for group, examples in (("constant", _CONSTANT), ("width", _WIDTH)):
        for lang, body, label in examples:
            yield group, lang, body, label
    for lang, examples in _PROTECTED.items():
        for body in examples:
            yield "protected", lang, body, "unknown"


def _sources():
    for group, lang, body, label in fixtures():
        if lang == "py":
            code = "def layout(start,limit,step,wide,cells):\n    " + body.replace("\n", "\n    ") + "\n"
        else:
            code = "class View { void layout(int start,boolean wide,int[] cells) { " + body + " } }"
        if code.count("@") != 1 or not code.isascii():
            raise ValueError("expected one marked ASCII loop")
        yield group, lang, code, label


def freeze():
    groups, expected, digest = Counter(), Counter(), sha256()
    for item in _sources():
        groups[item[0]] += 1
        expected[item[3]] += 1
        digest.update((json.dumps(item) + "\n").encode())
    if groups != _SIZES:
        raise ValueError("fixture denominators changed")
    return dict(schema=1, groups=groups, expected=expected, cases=groups.total(),
                inputsSha256=digest.hexdigest(), scorerSha256=sha256(Path(__file__).read_bytes()).hexdigest())


def _check(first, repeat, expected, ir, source, start):
    if first != repeat:
        return "unstable"
    fields = {"kind", "status", "complete", "reasons", "bounded", "proof", "header",
              "backEdge", "exitEdge", "evidence"}
    if set(first) != fields or first["kind"] != "loop-progress":
        return "shape"
    if first["status"] != expected:
        return "wrong" if first["status"] != "unknown" else "unresolved"
    if expected == "unknown":
        if (first["complete"] is not False or not first["reasons"] or first["evidence"]
                or any(first[k] is not None for k in ("bounded", "proof", "header", "backEdge", "exitEdge"))):
            return "unsafe-unknown"
        return "guarded"
    if (first["complete"] is not True or first["reasons"] or first["bounded"] is not (expected == "bounded")
            or first["proof"] not in _PROOFS[expected]):
        return "proof"
    header, back, exit_edge = first["header"], first["backEdge"], first["exitEdge"]
    if (not ir["complete"] or ir["selectedBlocks"] != [header] or back not in ir["edges"]
            or back["to"] != header):
        return "back-edge"
    exits = [e for e in ir["edges"] if e["from"] == header and e["kind"] == "false"]
    if exits != ([] if exit_edge is None else [exit_edge]):
        return "exit-edge"
    roles = []
    for item in first["evidence"]:
        if set(item) != {"role", "block", "line", "byteOffset"}:
            return "evidence-shape"
        at = item["byteOffset"]
        if (set(at) != {"start", "end"} or not 0 <= at["start"] < at["end"] <= len(source)
                or item["line"] != source.count("\n", 0, at["start"]) + 1
                or item["block"] not in {e["from"] for e in ir["edges"]}):
            return "location"
        if item["role"] == "loop" and at["start"] != start:
            return "selection"
        roles.append(item["role"])
    if roles not in (["loop", "guard"], ["loop", "guard", "initialization"],
                     ["loop", "guard", "initialization", "update"]):
        return "roles"
    return "proved"


def run(baseline):
    from jstring import Inspector

    report = freeze()
    counts, by_group, failures = Counter(), defaultdict(Counter), []
    cold = warm = size = 0
    fact = "ir" if baseline else "loops"
    for index, (group, lang, marked, expected) in enumerate(_sources()):
        file, source, start = "view." + lang, marked.replace("@", ""), marked.index("@")
        point = file, marked.count("\n", 0, start) + 1, start - marked.rfind("\n", 0, start)
        try:
            view = Inspector({file: source})
            before = perf_counter_ns()
            first = view.at_position(*point, facts=fact)["facts"][fact]
            middle = perf_counter_ns()
            repeat = view.at_position(*point, facts=fact)["facts"][fact]
            after = perf_counter_ns()
            cold += middle - before
            warm += after - middle
            size += len(json.dumps(first, sort_keys=True, separators=(",", ":")).encode())
            if baseline:
                outcome = "structural" if first["complete"] else "incomplete"
                if first != repeat:
                    outcome = "unstable"
            else:
                ir = view.at_position(*point, facts="ir")["facts"]["ir"]
                outcome = _check(first, repeat, expected, ir, source, start)
        except Exception as exc:
            outcome = "error-" + type(exc).__name__
        counts[outcome] += 1
        by_group[group][outcome] += 1
        if outcome not in {"structural", "incomplete", "proved", "guarded"}:
            failures.append(dict(index=index, outcome=outcome))
    return dict(report, fact=fact, counts=counts, byGroup=dict(by_group), failures=failures,
                coldMs=cold / 1e6, warmMs=warm / 1e6, factBytes=size)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--freeze", action="store_true", help="hash inputs and scorer without importing the engine")
    options.add_argument("--baseline", action="store_true", help="measure the existing IR query only")
    args = cli.parse_args()
    result = freeze() if args.freeze else run(args.baseline)
    print(json.dumps(result, sort_keys=True, indent=2))
    if result.get("failures"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
