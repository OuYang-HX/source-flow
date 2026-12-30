"""Independent size-of-object exercises. Never compile or execute the snippets."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import prod
from pathlib import Path
from time import perf_counter_ns


INPUTS = "1306e992ddc0083f0c2a33b37904ba9a7d01884add97f0b9c1343e71e08830bf"
LABELS = "cd65d45f4a35b839a02599b09eaff4fae9df0e64bf98fffbe561ec09844a7762"
BASE = "155ae25121c718f2f9a6d940e75f36a3ee3aa4a86efbe9aa4c1e357942d67e7c"
MODELS = ("ILP32", "LP64", "LLP64")
# Each triple is fixed independently of the implementation's profile table.
_WIDTH = {"char": (1, 1, 1), "short": (2, 2, 2), "int": (4, 4, 4),
          "long": (4, 8, 4), "long long": (8, 8, 8), "pointer": (4, 8, 8)}
_TYPES = ("char", "unsigned char", "short", "int", "long", "unsigned long", "long long")
_SHAPES = (
    ("local", "@shade", 0, ()),
    ("local", "*@shade", 1, ()),
    ("local", "@shade[6]", 0, (6,)),
    ("local", "@shade[2][5]", 0, (2, 5)),
    ("local", "*@shade[3]", 1, (3,)),
    ("parameter", "@shade", 0, ()),
    ("parameter", "*@shade", 1, ()),
    ("adjusted-parameter", "@shade[6]", 1, (6,)),
    ("adjusted-parameter", "@shade[]", 1, (None,)),
    ("adjusted-parameter", "@shade[][5]", 1, (None, 5)),
    ("adjusted-parameter", "*@shade[3]", 2, (3,)),
)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _place(file, prefix, token):
    start = len(prefix.encode())
    return dict(file=file, line=prefix.count("\n") + 1, byteOffset=dict(start=start, end=start + len(token.encode())))


def _label(file, site, operand, declaration, base, origin, pointers, dims, models):
    adjusted = origin == "adjusted-parameter"
    extents = dims[1:] if adjusted else dims
    kind = "pointer" if adjusted else "array" if dims else "pointer" if pointers else "scalar"
    values = []
    for model in models or ():
        key = "pointer" if pointers else base.removeprefix("unsigned ").removeprefix("signed ")
        unit = _WIDTH[key][MODELS.index(model)]
        values.append(dict(model=model, bytes=unit * (prod(extents) if kind == "array" else 1)))
    language = "C11" if file.endswith(".c") else "C++17"
    assumptions = [language + " isolated translation unit without external macros"]
    if models:
        assumptions += ["8-bit bytes and no integer padding", "short 16, int 32, long long 64"]
        if pointers:
            assumptions.append("modeled object pointers have the storage width of void *")
    return dict(complete=True, **site, operand=operand, declaration=declaration, baseType=base,
                origin=origin, objectKind=kind, pointerDepth=pointers, extents=list(extents),
                declaredExtents=list(dims), values=values, assumptions=assumptions)


def _case(ext, params, locals_, expr, *, base="int", origin="local", pointers=0, dims=(), models=MODELS,
          suffix="", boundary=None, policy="ordinary", category="matrix", operand="shade"):
    file = "Palette." + ext
    prefix = f"// 色板\nint panel({params}) {{\n{locals_}return "
    declaration = _place(file, prefix.split("@")[0], operand) if "@" in prefix else None
    prefix = prefix.replace("@", "")
    site = _place(file, prefix, expr)
    query = dict(**site, source=prefix + expr + ";" + suffix + "\n}\n",
                 models=None if models is None else list(models), policy=policy)
    if boundary:
        return query, dict(**site, complete=False, category="control", boundary=boundary)
    _require(expr.count(operand) == 1 and (declaration is None) == (origin == "type"), "bad site marker")
    op = _place(file, prefix + expr.split(operand)[0], operand)
    return query, dict(category=category, **_label(file, site, op, declaration, base, origin, pointers, dims, models))


def _known(ext):
    spellings = ("sizeof shade", "sizeof(shade)", "sizeof ((shade))")
    for i, base in enumerate(_TYPES):
        for j, (origin, text, depth, dims) in enumerate(_SHAPES):
            decl = base + " " + text
            params, local = ("void", decl + ";\n") if origin == "local" else (decl, "")
            for models in (MODELS, None):
                yield _case(ext, params, local, spellings[(i + j) % 3], base=base, origin=origin,
                            pointers=depth, dims=dims, models=models)
    for text, base, depth, dims in (
        ("char", "char", 0, ()), ("short int", "short", 0, ()), ("int", "int", 0, ()),
        ("unsigned long int", "unsigned long", 0, ()), ("long long", "long long", 0, ()),
        ("void *", "void", 1, ()), ("const int *", "int", 1, ()),
        ("short [2][3]", "short", 0, (2, 3)), ("long *[4]", "long", 1, (4,)),
    ):
        yield _case(ext, "void", "", f"sizeof({text})", operand=text, origin="type",
                    base=base, pointers=depth, dims=dims, category="type")
    for params, locals_, base, depth, dims, models, suffix in (
        ("void", "long *paint, @shade[4]; ", "long", 0, (4,), MODELS, ""),
        ("void", "int shade[3]; { long @shade = 0; ", "long", 0, (), MODELS, "}"),
        ("int shade", "{ unsigned char @shade[3]; ", "unsigned char", 0, (3,), MODELS, "}"),
        ("void", "short @shade[4] = {0}; ", "short", 0, (4,), ("LLP64",), ""),
        ("void", "const volatile unsigned long @shade = 0; ", "unsigned long", 0, (), ("LP64", "ILP32"), ""),
        ("void", "long *const @shade = 0; ", "long", 1, (), MODELS, ""),
        ("void", "long **@shade; ", "long", 2, (), MODELS, ""),
        ("void", "double @shade; ", "double", 0, (), None, ""),
    ):
        yield _case(ext, params, locals_, "sizeof (shade)", suffix=suffix, base=base,
                    pointers=depth, dims=dims, models=models, category="binding")
    yield _case(ext, "const long *@shade[2][3]", "", "sizeof (shade)", base="long", pointers=2,
                dims=(2, 3), origin="adjusted-parameter", category="binding")


def _unknown(ext):
    for params, locals_, expr, boundary in (
        ("void", "int shade[0]; ", "sizeof shade", "zero"),
        ("void", "int shade[] = {1,2}; ", "sizeof(shade)", "inferred"),
        ("int n", "int shade[n]; ", "sizeof shade", "variable"),
        ("int n, int shade[n]", "", "sizeof shade", "variable-parameter"),
        ("void", "int shade[2+3]; ", "sizeof shade", "computed-bound"),
        ("void", "int shade[1024][1024][1024]; ", "sizeof shade", "product-limit"),
        ("void", "int shade[4]; ", "sizeof(shade[0])", "element"),
        ("int *shade", "", "sizeof(*shade)", "indirection"),
        ("int shade", "", "sizeof(shade + 1)", "arithmetic"),
        ("void", "typedef int Tone; Tone shade; ", "sizeof shade", "alias"),
        ("void", "int (*shade)[3]; ", "sizeof shade", "pointer-to-array"),
        ("void", "int (*shade)(int); ", "sizeof shade", "function-pointer"),
        ("void", "", "sizeof(void)", "void"),
        ("void", "", "sizeof(int[])", "incomplete"),
        ("void", "", "sizeof(unbound)", "absent"),
        ("void", "struct Ink { int step; } shade; ", "sizeof shade", "record"),
        ("void", "float shade; ", "sizeof shade", "profile-gap"),
        ("void", "int shade, shade; ", "sizeof shade", "duplicate"),
        ("void", "int shade; ", "shade", "wrong-selection"),
    ):
        yield _case(ext, params, locals_, expr, boundary=boundary)
    if ext == "c":
        yield _case(ext, "int shade[static 4]", "", "sizeof shade", boundary="bracket-static")
    else:
        yield _case(ext, "int (&shade)[4]", "", "sizeof shade", boundary="array-ref")
    for policy, models in (("empty", ()), ("repeated", ("LP64", "LP64")), ("absent-model", ("ILP64",)),
                           ("stale", MODELS), ("wrong-file", MODELS), ("mapping", MODELS)):
        yield _case(ext, "void", "int shade[3]; ", "sizeof(shade)", policy=policy,
                    models=models, boundary="contract")
    for prefix, reason in (("#define INK int\n", "macro"), (" " * 32768, "source-limit")):
        query, label = _case(ext, "void", "int shade; ", "sizeof(shade)", boundary=reason)
        query["source"] = prefix + query["source"]
        for item in (query, label):
            item["line"] += prefix.count("\n")
            item["byteOffset"] = {k: v + len(prefix) for k, v in item["byteOffset"].items()}
        yield query, label


def freeze():
    pairs = [(q, y) for ext in ("c", "cpp") for stream in (_known, _unknown) for q, y in stream(ext)]
    _require(len({digest(q) for q, _ in pairs}) == len(pairs), "duplicate query")
    inputs, labels = [], []
    for index, (query, label) in enumerate(sorted(pairs, key=lambda p: digest(p[0])), 1):
        inputs.append(dict(id=index, **query))
        labels.append(dict(id=index, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                categories=Counter(x["category"] for x in labels),
                origins=Counter(x.get("origin", "unknown") for x in labels),
                kinds=Counter(x.get("objectKind", "unknown") for x in labels),
                modelCounts=Counter(len(y["values"]) for y in labels if y["complete"]))


def engine_digest():
    h = sha256()
    root = Path(__file__).resolve().parents[2] / "jstring"
    for path in sorted(root.rglob("*.py")):
        h.update(encode([path.relative_to(root).as_posix(), sha256(path.read_text(encoding="utf-8").encode()).hexdigest()]))
    return h.hexdigest()


def _read(query, baseline):
    from jstring import Inspector

    models = query["models"]
    if baseline and (query["policy"] != "ordinary" or not models or len(models) < 2):
        return dict(missing="outside-comparison")
    file, span = query["file"], query["byteOffset"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    ev = view.evaluator
    start, end = span["start"], span["end"]
    node = ev.exact_node(file, start, end)
    if node is None:
        return dict(missing="no-exact-node" if ev.root_of(file) else "parse-gap")
    if baseline:
        begin = perf_counter_ns()
        answer = view.assess(file, start, end, fact="data_models", contract={"models": models})
        return dict(fact=answer["facts"]["data_models"], elapsed=perf_counter_ns() - begin)

    from jstring.data_models import DataModelContract
    from jstring.dataflow import DataFlow
    from jstring.size_measure import describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(node), ev.language_of(file))
    req = None
    if models is not None:
        other = query["policy"] == "wrong-file"
        target = (Inspector(snapshot).evaluator.exact_node(file, start, end)
                  if query["policy"] == "stale" else node)
        req = DataModelContract("Other." + file.split(".")[-1] if other else file, target, tuple(models))
        if query["policy"] == "mapping":
            req = {"models": models}
    begin = perf_counter_ns()
    fact = describe(flow, file, node, unit, contract=req)
    row = dict(elapsed=perf_counter_ns() - begin, fact=json.loads(encode(fact)))
    try:
        row["repeat"] = json.loads(encode(describe(flow, file, node, unit, contract=req)))
    except Exception as exc:
        row["repeatError"] = type(exc).__name__
    return row


def predict(inputs, baseline):
    _require(digest(inputs) == INPUTS, "input mismatch")
    engine = engine_digest()
    _require(not baseline or engine == BASE, "baseline mismatch")
    begin = perf_counter_ns()
    rows, times = [], []
    for q in inputs:
        try:
            result = _read(q, baseline)
        except Exception as exc:
            result = dict(error=type(exc).__name__)
        if "elapsed" in result:
            times.append(result.pop("elapsed"))
        rows.append(dict(id=q["id"], **result))
    return (dict(inputs=INPUTS, engine=engine, baseline=baseline, rows=rows),
            dict(wallNs=perf_counter_ns() - begin, firstNs=sum(times), calls=len(times)))


def _bytes(label, fact):
    if not fact["complete"]:
        return "unresolved"
    expected = [dict(model=x["model"], value=str(x["bytes"])) for x in label["values"]]
    return "matched-values" if fact["values"] == expected else "wrong-values"


def _check(label, fact):
    if fact["kind"] != "size-measure" or fact["byteOffset"] != label["byteOffset"] or fact["line"] != label["line"]:
        return "wrong-selection"
    if fact["complete"] is not label["complete"]:
        return "unresolved" if label["complete"] else "overclaim"
    if not fact["complete"]:
        clear = (fact["reasons"] and isinstance(fact["reasons"], list)
                 and all(type(s) is str and s for s in fact["reasons"])
                 and fact["values"] == fact["assumptions"] == [] and fact["objectKind"] == "unknown"
                 and fact["origin"] == "unknown" and fact["declaration"] is fact["operand"] is None)
        return "correct" if clear else "malformed-unknown"
    if fact["reasons"] != []:
        return "schema"
    for key in ("objectKind", "origin", "declaration", "operand", "baseType", "pointerDepth",
                "extents", "declaredExtents", "assumptions", "values"):
        if encode(label[key]) != encode(fact[key]):
            return "wrong-" + key
    return "correct"


def score(labels, predictions):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS, "registration mismatch")
    rows, old = predictions["rows"], predictions["baseline"]
    _require([r["id"] for r in rows] == [y["id"] for y in labels], "row drift")
    outcomes, groups, comparison, controls, misses = Counter(), Counter(), Counter(), Counter(), []
    for label, row in zip(labels, rows):
        comparable = len(label.get("values", ())) >= 2
        try:
            if old and not comparable:
                outcome = "outside-comparison"
            elif "fact" not in row:
                outcome = row.get("missing", "exception")
            elif old:
                outcome = _bytes(label, row["fact"])
            elif encode(row["fact"]) != encode(row.get("repeat")):
                outcome = "unstable"
            else:
                outcome = _check(label, row["fact"])
        except (TypeError, ValueError, KeyError):
            outcome = "schema"
        outcomes[outcome] += 1
        groups[label.get("origin", "unknown") + "/" + outcome] += 1
        if comparable:
            comparison[outcome] += 1
        if "boundary" in label:
            controls[label["boundary"] + "/" + outcome] += 1
        if outcome not in {"correct", "matched-values", "outside-comparison"}:
            misses.append([label["id"], outcome])
    return dict(outcomes=outcomes, groups=groups, comparison=comparison, controls=controls, misses=misses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    for stage, paths in (("freeze", ("inputs", "labels")), ("predict", ("inputs", "responses")),
                         ("score", ("labels", "responses", "out"))):
        command = commands.add_parser(stage)
        for field in paths:
            command.add_argument("--" + field, type=Path, required=True)
        if stage == "predict":
            command.add_argument("--baseline", action="store_true")
    args = parser.parse_args()

    def save(path, data):
        with path.open("xb") as f:
            f.write(encode(data))

    if args.stage == "freeze":
        inputs, labels = freeze()
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "generator drift")
        save(args.inputs, inputs)
        save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.stage == "predict":
        predictions, timing = predict(json.loads(args.inputs.read_bytes()), args.baseline)
        save(args.responses, predictions)
        report = dict(responses=digest(predictions), engine=predictions["engine"], **timing)
    else:
        result = score(json.loads(args.labels.read_bytes()), json.loads(args.responses.read_bytes()))
        save(args.out, result)
        report = dict(outcomes=result["outcomes"], comparison=result["comparison"])
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
