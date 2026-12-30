"""Frozen painting predicate transfer panel. Only capture imports the candidate."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns

LOCK = "54b1905e557129ded58ad5baf2866f5404004ca591f8b55025484f7fa532bc90"
LANGS = "java js ts tsx ets py go c cpp rs sql".split()
FACT = "boolean_outcomes"


def encode(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(x):
    return sha256(encode(x)).hexdigest()


def interpret(tree, env):
    if isinstance(tree, str):
        return env[tree]
    if not isinstance(tree, tuple):
        return tree
    op, *args = tree
    x = interpret(args[0], env)
    if op.startswith("is"):
        return (x is args[1]) != (op == "isnot")
    if op == "!":
        return None if x is None else not x
    y = interpret(args[1], env)
    if op == "&":
        return False if False in (x, y) else None if None in (x, y) else True
    if op == "|":
        return True if True in (x, y) else None if None in (x, y) else False
    if op not in ("=", "!="):
        raise ValueError(op)
    return None if None in (x, y) else (x == y) == (op == "=")


def oracle(tree, inputs):
    domains = [(False, True, None) if i["nullable"] else (False, True) for i in inputs]
    values = {}
    counts = dict(true=0, false=0, null=0)
    witnesses = dict.fromkeys(counts)
    for row in product(*domains):
        result = interpret(tree, dict(zip((i["name"] for i in inputs), row)))
        values[row] = result
        key = {True: "true", False: "false", None: "null"}[result]
        counts[key] += 1
        if witnesses[key] is None:
            witnesses[key] = list(row)
    essential = []
    for j in range(len(inputs)):
        if any(v is not values[r[:j] + (False,) + r[j+1:]] for r, v in values.items()):
            essential.append(j)
    verdict = next(("always-" + k for k, n in counts.items() if n == len(values)), "mixed")
    return dict(complete=True, verdict=verdict, counts=counts, witnesses=witnesses, essential=essential)


def render(t, lang):
    if isinstance(t, str):
        return t
    if not isinstance(t, tuple):
        if lang == "c":
            return "(a == a)" if t else "(a != a)"
        if lang == "py":
            return str(t)
        return "NULL" if t is None else str(t).lower()
    op, *rest = t
    x = render(rest[0], lang)
    if op.startswith("is"):
        return "(" + x + (" IS " if op == "is" else " IS NOT ") + str(rest[1]).upper().replace("NONE", "UNKNOWN") + ")"
    ops = {"!": "!", "&": "&&", "|": "||", "=": "==", "!=": "!="}
    if lang in ("py", "sql"):
        ops.update({"!": "not ", "&": "and", "|": "or"})
    if lang == "sql":
        ops.update({"=": "=", "!=": "<>"})
    if lang in ("js", "ts", "tsx", "ets"):
        ops.update({"=": "===", "!=": "!=="})
    if op == "!":
        return "(" + ops[op] + x + ")"
    return f"({x} {ops[op]} {render(rest[1], lang)})"


def wrap(lang, names, expr, branch):
    if lang == "sql":
        return ("SELECT * FROM palette WHERE @;" if branch else "SELECT @ FROM palette;").replace("@", expr)
    params = ", ".join({
        "js": n, "py": n, "go": n+" bool", "rs": n+": bool", "java": "boolean "+n,
        "c": "_Bool "+n, "cpp": "bool "+n,
    }.get(lang, n+": boolean") for n in names)
    if lang == "py":
        body = "if @:\n        return True\n    return False" if branch else "return @"
        return f"def paint({params}):\n    " + body.replace("@", expr)
    signature = {
        "java": "static boolean paint(#)", "js": "function paint(#)", "go": "func paint(#) bool",
        "rs": "fn paint(#) -> bool", "c": "_Bool paint(#)", "cpp": "bool paint(#)",
    }.get(lang, "function paint(#): boolean").replace("#", params)
    cond = "@" if lang in ("rs", "go") else "(@)"
    body = "if "+cond+" { return true; } return false;" if branch else "return @;"
    if lang == "c":
        body = body.replace("true", "1").replace("false", "0")
    src = signature+" { "+body.replace("@", expr)+" }"
    return "class Palette { "+src+" }" if lang == "java" else src


def generate():
    rows = []
    a,b,c,d,e,f = "abcdef"
    for lang in LANGS:
        def add(group, tree, names="a", nullable="", branch=False, invalid=False):
            expr = render(tree, lang)
            source = ("# 色\n" if lang == "py" else "-- 色\n" if lang == "sql" else "// 色\n")
            template = source + wrap(lang, names, "@", branch)+"\n"
            start = template.encode().index(b"@")
            source = template.replace("@", expr)
            inputs = [dict(name=n, nullable=n in nullable) for n in names]
            if invalid:
                inputs[0]["name"] = "sky"
            expected = (dict(complete=False, verdict="unknown", counts=None, witnesses=None, essential=None)
                        if group == "guard" else oracle(tree, inputs))
            rows.append(dict(id=f"{len(rows):04}", group=group, language=lang, source=source,
                             file="Palette."+lang, byteOffset=dict(start=start, end=start+len(expr.encode())),
                             contract=dict(inputs=inputs), expected=expected))

        for i, t in enumerate([a, ("!",a), ("=",a,a), ("!=",a,a), ("&",a,("!",a)), ("|",a,("!",a)),
                               ("=",a,True), ("!=",False,("!",a))]):
            add("core", t, branch=i%2==1)
        for op in ("&","|","=","!="):
            x = (op, ("!",b), a)
            for j,t in enumerate([x, ("!",x), ("&",x,("!",x)), ("|",x,("!",x)), ("=",x,b)]):
                add("core", t, "ab", branch=j%2==0)
            add("wide", (op, ("|",x,("&",c,d)), ("!=" ,e, ("&",f,a))), "abcdef", branch=op=="|")
        if lang == "sql":
            for mask in ("a","b","ab"):
                for op in ("&","|","=","!="):
                    add("nullable", (op,b,("!",a)), "ab", mask, op=="=")
            for op in ("is","isnot"):
                for y in (True,False,None):
                    add("nullable", (op, a, y), "a","a", y is False)
            for t in [("=",a,None), ("|",a,None), ("&",None,a), ("|",a,("!",a))]:
                add("nullable", t,"a","a")
            for syntax in ("(a IS NULL)", "(a IS NOT NULL)"):
                add("guard", syntax,"a","a")
                rows[-1].update(group="nullable", expected=oracle(("isnot" if "NOT" in syntax else "is",a,None), rows[-1]["contract"]["inputs"]))
        chain = a
        for n in "bcdefghijklmnop":
            chain = ("|",chain,n)
        add("boundary", chain,"abcdefghijklmnop")
        add("guard", ("|",chain,"q"),"abcdefghijklmnopq")
        add("guard","brush(a)")
        add("guard", ("&",a,"sky"))
        add("guard","(a + 1)")
        add("guard", a, invalid=True)
        if lang == "sql":
            add("guard", chain,"abcdefghijklmnop","a")
        else:
            add("guard", "(a := not a)" if lang=="py" else "(a = !a)")
    return rows


def panel():
    rows = generate()
    if digest(rows) != LOCK:
        raise ValueError("panel mismatch")
    return rows


def engine_digest(root):
    acc = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p:p.relative_to(root).as_posix()):
        acc.update(encode([path.relative_to(root).as_posix(),sha256(path.read_text(encoding="utf8").encode()).hexdigest()])+b"\n")
    return acc.hexdigest()


def capture(engine, reverse):
    import jstring
    root = Path(jstring.__file__).parent
    if engine_digest(root) != engine:
        raise ValueError("engine mismatch")
    rows = panel()
    entries = []
    for q in rows[::-1] if reverse else rows:
        start = perf_counter_ns()
        try:
            inspector = jstring.Inspector({q["file"]:q["source"]})
        except Exception as exc:
            inspector = None
            error = type(exc).__name__
        setup = perf_counter_ns()-start
        span = q["byteOffset"]
        replies, elapsed, originals = [], [], []
        for _ in range(2):
            start = perf_counter_ns()
            try:
                raw = inspector.assess(q["file"],span["start"],span["end"],fact=FACT,
                                       contract=json.loads(encode(q["contract"]))) if inspector is not None else dict(error=error)
                replies.append(json.loads(encode(raw)))
                originals.append(raw)
            except Exception as exc:
                replies.append(dict(error=type(exc).__name__))
                originals.append(replies[-1])
            elapsed.append(perf_counter_ns()-start)
        entries.append(dict(id=q["id"], setup_ns=setup, query_ns=elapsed, replies=replies, after=originals))
    if engine_digest(root) != engine:
        raise ValueError("engine drift")
    return dict(engine=engine, panel=LOCK, reverse=reverse, entries=entries)


def matches(q, answer):
    try:
        if any(encode(answer[k]) != encode(q[k]) for k in ("file","byteOffset")):
            return False
        fact = answer["facts"][FACT]
        if any(encode(fact[k]) != encode(v) for k,v in q["expected"].items()):
            return False
        field = "evidence" if q["expected"]["complete"] else "reasons"
        return type(fact[field]) is list and bool(fact[field]) and all(bool(x) for x in fact[field])
    except (TypeError,KeyError):
        return False


def score(engine, runs):
    rows = panel()
    totals, passes, errors = Counter(), Counter(), Counter()
    for i,run in enumerate(runs):
        if (run["panel"] != LOCK or run["engine"] != engine or run["reverse"] is not bool(i)
                or [x["id"] for x in run["entries"]] != [q["id"] for q in rows[::(-1 if i else 1)]]):
            raise ValueError("run mismatch")
    for q, x, y in zip(rows,runs[0]["entries"],reversed(runs[1]["entries"]),strict=True):
        key = q["language"]+"/"+q["group"]
        totals[key] += 1
        if any(len(z["replies"]) != 2 for z in (x,y)):
            raise ValueError("missing response")
        answers = x["replies"]+y["replies"]
        unstable = len(set(map(encode,answers))) != 1 or any(encode(z["after"]) != encode(z["replies"]) for z in (x,y))
        if unstable:
            errors["unstable"] += 1
        if not all(matches(q,a) for a in answers):
            errors["incorrect"] += 1
        elif not unstable:
            passes[key] += 1
    return dict(total=len(rows), passed=sum(passes.values()), totals=totals, passes=passes, errors=errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["panel","forward","reverse","score"])
    parser.add_argument("--engine")
    parser.add_argument("--directory", type=Path, default=Path.cwd())
    args = parser.parse_args()
    paths = [args.directory/(name+".json") for name in ("forward","reverse")]
    if args.mode == "panel":
        print(LOCK, Counter(q["group"] for q in panel()))
    elif not args.engine:
        parser.error("--engine required")
    elif args.mode == "score":
        result = score(args.engine,[json.loads(p.read_bytes()) for p in paths])
        print(encode(result).decode())
        raise SystemExit(int(result["passed"] != result["total"]))
    else:
        reverse = args.mode == "reverse"
        data = encode(capture(args.engine, reverse))
        with paths[reverse].open("xb") as out:
            out.write(data)
        print(sha256(data).hexdigest())
