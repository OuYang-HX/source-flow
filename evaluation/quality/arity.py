"""Frozen, hand-labelled argument binding examples for ordinary declarations."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

_FILES = {"java": "T.java", "python": "f.py", "javascript": "f.js", "typescript": "f.ts",
          "go": "f.go", "rust": "f.rs"}
_FIXED = {"java": "int x, int y", "python": "x, y", "javascript": "x, y",
          "typescript": "x: number, y: number", "go": "x, y int", "rust": "x: i32, y: i32"}


def _query(lang, source, expression, expected=None):
    offset = source.encode().rindex(expression.encode())
    end = offset + len(expression.encode())
    return dict(language=lang, query=[_FILES[lang], source, offset, end], expected=expected)


def _case(lang, signature, actual, parameters, minimum, positional, argc, issues=(), keywords=0):
    expr = f"combine({actual})"
    if lang == "java":
        source = f"class T {{ static int combine({signature}) {{ return 1; }} static int f() {{ return {expr}; }} }}"
    elif lang == "go":
        source = f"package p\nfunc combine({signature}) int {{ return 1 }}\nfunc f() int {{ return {expr} }}"
    elif lang == "rust":
        source = f"fn combine({signature}) -> i32 {{ 1 }} fn f() -> i32 {{ {expr} }}"
    elif lang == "python":
        source = f"def combine({signature}):\n    return 1\ndef f():\n    return {expr}\n"
    else:
        source = f"function combine({signature}) {{ return 1; }} function f() {{ return {expr}; }}"
    mode = {"python": "binding", "javascript": "permissive"}.get(lang, "static")
    comparison = "equal" if argc == parameters else "fewer" if argc < parameters else "more"
    expected = dict(mode=mode, arguments=argc, parameters=parameters, keywords=keywords,
                    minArgs=minimum, maxArgs=None if mode == "permissive" else parameters,
                    maxPositional=positional, comparison=comparison, issues=sorted(issues),
                    contract="incompatible" if issues else "compatible",
                    declarationOffset=source.encode().index(b"combine"))
    return _query(lang, source, expr, expected)


def cases():
    missing, excess = ("missingRequired",), ("tooManyPositional",)
    # Ordinary declarations. In JavaScript both count differences are legal.
    for lang, signature in _FIXED.items():
        if lang == "javascript":
            yield _case(lang, "", "", 0, 0, None, 0)
            yield _case(lang, "", "1", 0, 0, None, 1)
            yield _case(lang, signature, "", 2, 0, None, 0)
            yield _case(lang, signature, "3", 2, 0, None, 1)
            yield _case(lang, signature, "3, 5", 2, 0, None, 2)
            yield _case(lang, signature, "3, 5, 7", 2, 0, None, 3)
            yield _case(lang, "x, y = 5", "3", 2, 0, None, 1)
            continue
        yield _case(lang, "", "", 0, 0, 0, 0)
        yield _case(lang, "", "1", 0, 0, 0, 1, excess)
        yield _case(lang, signature, "", 2, 2, 2, 0, missing)
        yield _case(lang, signature, "3", 2, 2, 2, 1, missing)
        yield _case(lang, signature, "3, 5", 2, 2, 2, 2)
        yield _case(lang, signature, "3, 5, 7", 2, 2, 2, 3, excess)

    for sig in ("x: number, y?: number", "x: number, y: number = 5"):
        yield _case("typescript", sig, "", 2, 1, 2, 0, missing)
        yield _case("typescript", sig, "3", 2, 1, 2, 1)
        yield _case("typescript", sig, "3, 5", 2, 1, 2, 2)
        yield _case("typescript", sig, "3, 5, 7", 2, 1, 2, 3, excess)
    sig = "x: number = 5, y: number"
    yield _case("typescript", sig, "3", 2, 2, 2, 1, missing)
    yield _case("typescript", sig, "undefined, 3", 2, 2, 2, 2)

    sig = "x: int, y: int = 5"
    for actual, argc, named, problems in (
        ("", 0, 0, missing), ("3", 1, 0, ()), ("x=3", 1, 1, ()), ("y=3", 1, 1, missing),
        ("y=3, x=5", 2, 2, ()), ("3, y=7", 2, 1, ()), ("3, x=7", 2, 1, ("duplicateBinding",)),
        ("3, z=7", 2, 1, ("unexpectedKeyword",)), ("3, 4, 5", 3, 0, excess),
    ):
        yield _case("python", sig, actual, 2, 1, 2, argc, problems, named)
    sig = "x, /, y=5, *, scale"
    for actual, argc, named, problems in (
        ("3, scale=4", 2, 1, ()), ("3, y=1, scale=4", 3, 2, ()),
        ("3, 4, scale=1", 3, 1, ()), ("3, y=1", 2, 1, missing),
        ("3, 4, 5", 3, 0, (*excess, *missing)),
        ("x=3, scale=2", 2, 2, ("positionalOnlyKeyword", *missing)),
    ):
        yield _case("python", sig, actual, 3, 2, 2, argc, problems, named)
    yield _case("python", "*, x, y=0", "x=3", 2, 1, 0, 1, (), 1)
    yield _case("python", "*, x, y=0", "3", 2, 1, 0, 1, (*missing, *excess))

    for lang, declarations, call in (
        ("java", "static int combine(int x){return x;} static int combine(int x,int y){return y;}", "combine(1)"),
        ("java", "static int combine(int x){return x;} static int combine(int x,int y){return y;}", "combine()"),
        ("java", "static int combine(int... xs){return 1;}", "combine(3, 5)"),
        ("java", "static <U> int combine(U x){return 1;}", "combine(3)"),
        ("java", "int combine(int x){return x;}", "new T().combine(3)"),
        ("go", "func combine(xs ...int) int {return 1}", "combine(3, 5)"),
        ("go", "func combine(x,y int) int {return x}\nfunc pair() (int,int) {return 2,3}", "combine(pair())"),
        ("go", "func combine(x,y int) int {return x}\nfunc pair() (int,int) {return 2,3}", "combine((pair()))"),
        ("go", "func combine(x int) int {return x}", "other(3)"),
        ("rust", "fn combine<U>(x: U) -> i32 {1}", "combine(3)"),
        ("rust", "use m::combine;", "combine(3)"),
        ("rust", "fn combine(x:i32) -> i32 {x}", "other(3)"),
    ):
        if lang == "java":
            source = f"class T {{ {declarations} static int f() {{return {call};}} }}"
        elif lang == "go":
            source = f"package p\n{declarations}\nfunc f() int {{return {call}}}"
        else:
            source = f"{declarations} fn f() -> i32 {{ {call} }}"
        yield _query(lang, source, call)
    for lang, source, call in (
        ("python", "def combine(*xs): return 1\ndef f(): return combine(1, 2)\n", "combine(1, 2)"),
        ("python", "def combine(x): return x\ndef f(xs): return combine(*xs)\n", "combine(*xs)"),
        ("python", "def combine(x): return x\ndef f(xs): return combine(**xs)\n", "combine(**xs)"),
        ("python", "def combine(x): return x\ndef f(combine): return combine()\n", "combine()"),
        ("python", "@wrap\ndef combine(x): return x\ndef f(): return combine()\n", "combine()"),
        ("python", "def combine(x): return x\ndef f():\n    combine.__defaults__ = (3,)\n    return combine()\n",
         "combine()"),
        ("python", "class T:\n    def combine(self,x): return x\n    def f(self): return self.combine(2)\n",
         "self.combine(2)"),
        ("javascript", "function combine(...xs){return 1;} function f(){return combine(3);}", "combine(3)"),
        ("javascript", "function combine(x){return x;} function f(xs){return combine(...xs);}", "combine(...xs)"),
        ("javascript", "function combine(x){return x;} function f(combine){return combine();}", "combine()"),
        ("javascript", "function combine(x){return x;} function f(){combine = g;return combine(3);}", "combine(3)"),
        ("javascript", "function combine(x){return x;} function f(){return combine?.(3);}", "combine?.(3)"),
        ("typescript", "function combine(x:number):number; function combine(x?:number){return 1;} "
                       "function f(){return combine();}", "combine()"),
        ("typescript", "function combine(this:void, x:number){return x;} function f(){return combine(3);}",
         "combine(3)"),
        ("typescript", "function combine(x:void){return 1;} function f(){return combine();}", "combine()"),
        ("typescript", "function combine(...xs:number[]){return 1;} function f(){return combine(3);}", "combine(3)"),
        ("go", "package p\nfunc combine(x int) int{return x}\nfunc f(combine func() int) int{return combine()}",
         "combine()"),
        ("rust", "fn combine(x:i32)->i32{x} fn f(combine:fn()->i32)->i32{combine()}", "combine()"),
    ):
        yield _query(lang, source, call)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _measure(mode, queries):
    from jstring import Inspector
    from jstring.direct_calls import Unresolved
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if mode == "arity":
        from jstring.arity import describe

    def ask(resolver, file, node, unit):
        if mode == "arity":
            return describe(resolver, file, node, unit)
        try:
            target = resolver.resolve(file, node)
        except Unresolved as exc:
            return "countMismatch" if str(exc) == "argument count mismatch" else "unknown"
        return dict(declarationOffset=target.unit.child_by_field_name("name").start_byte)

    answers = []
    cold = warm = 0
    for file, source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        node = view.evaluator.exact_node(file, start, end)
        if not node or node.byte_range != (start, end) or view.evaluator.root_of(file).has_error:
            raise ValueError("invalid source or selection")
        unit = view._unit(enclosing(node), view.evaluator.language_of(file))
        resolver = TypedCalls(view.evaluator, unit_for=view._unit)
        answer = ask(resolver, file, node, unit)
        t1 = perf_counter_ns()
        repeat = ask(resolver, file, node, unit)
        t2 = perf_counter_ns()
        cold += t1 - t0
        warm += t2 - t1
        if answer != repeat:
            raise ValueError("unstable answer")
        if mode == "arity":
            if answer["complete"]:
                sites = {row["role"]: row for row in answer["evidence"]}
                if answer["reasons"] or not {"call", "arguments", "declaration", "parameters"} <= sites.keys():
                    raise ValueError("missing declaration or argument evidence")
                if sites["declaration"]["file"] != file or sites["call"]["byteOffset"] != dict(start=start, end=end):
                    raise ValueError("incorrect source location")
                answer = {k: v for k, v in answer.items() if k not in {"complete", "evidence", "reasons"}}
                answer["declarationOffset"] = sites["declaration"]["byteOffset"]["start"]
            else:
                if not answer["reasons"] or answer["contract"] != "unknown" or answer.get("issues"):
                    raise ValueError("unexplained incomplete answer")
                answer = None
        answers.append(answer)
    return answers, cold, warm


def run(mode, rows):
    queries = [r["query"] for r in rows]
    if len({_digest(q) for q in queries}) != len(queries):
        raise ValueError("duplicate query")
    answers, cold, warm = _measure(mode, queries)
    scores = {}
    for row, answer in zip(rows, answers, strict=True):
        expected = row["expected"]
        language = scores.setdefault(row["language"], {})
        groups = ("control",) if expected is None else ("labelled", expected["contract"], expected["comparison"])
        for group in groups:
            count = language.setdefault(group, Counter())
            count["queries"] += 1
            if mode == "baseline":
                if isinstance(answer, str):
                    count[answer] += 1
                else:
                    count["resolved"] += 1
                    if expected and answer["declarationOffset"] != expected["declarationOffset"]:
                        count["wrongDeclaration"] += 1
            elif answer is None:
                count["unknown"] += 1
            elif expected is None:
                count["answered"] += 1
            else:
                count["correctFact" if expected == answer else "wrongFact"] += 1
                if answer["contract"] != expected["contract"]:
                    count["wrongContract"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, answers=answers, coldNs=cold, warmNs=warm)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=("freeze", "baseline", "arity"), required=True)
    cli.add_argument("--cases", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    frozen = list(cases())
    if args.mode == "freeze":
        with args.cases.open("x", encoding="utf-8") as stream:
            json.dump(frozen, stream, sort_keys=True)
        print(_digest(frozen))
        return
    if args.out is None:
        cli.error("measurement requires --out")
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if _digest(rows) != _digest(frozen):
        raise ValueError("frozen input changed")
    report = run(args.mode, rows)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps(report["scores"], sort_keys=True))


if __name__ == "__main__":
    main()
