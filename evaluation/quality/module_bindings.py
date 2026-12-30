"""Module namespace and builtin lookup on inert Python teaching text."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from . import binding_paths as functions
from . import public_python_bindings as pinned


LOOKUP = "module_bindings"
FROZEN = "958fae4d050014cf9a4b6a0cf3da66656605e78cb29392bda7309be6390d2334"
_EXPECT = {
    # Whole lookup, module dictionary, successful and failed lookup sources.
    "local": ("assigned", "assigned", ["module"]),
    "absent": ("missing", "missing", ["absent"]),
    "partial": ("mixed", "mixed", ["absent", "module"]),
    "builtin": ("assigned", "missing", ["builtin"]),
    "fallback": ("assigned", "mixed", ["builtin", "module"]),
    "guard": ("unknown", "unknown", []),
}


def cases():
    rows = []

    def put(key, outcome, source):
        before, name, after = ("# 排版\n" + source + "\n").split("§")
        start = len(before.encode())
        status, namespace, sources = _EXPECT[outcome]
        rows.append(dict(key=key, group=group, source=before + name + after,
                         span=[start, start + len(name.encode())], line=before.count("\n") + 1,
                         outcome=outcome, status=status, namespaceStatus=namespace, sourceKinds=sources))

    group = "names"
    put("store", "local", "间隔 = 2\nrow = §间隔§")
    put("future", "absent", "row = §pad§\npad = 2")
    put("annotation", "absent", "step: int\nrow = §step§")
    put("annotation-value", "local", "step: int = 4\nrow = §step§")
    put("remove", "absent", "step = 2\ndel step\nrow = §step§")
    put("restore", "local", "step = 2\ndel step\nstep = 3\nrow = §step§")
    put("before-update", "absent", "§width§ += 3")
    put("before-chain", "absent", "height = width = §width§")
    put("assignment-chain", "local", "height = width = 3\nrow = §width§")
    put("tuple-unpack", "local", "line, *marks = (1, 2)\npage = §marks§")
    put("normalized", "local", "K = 4\nwidth = §K§")
    put("named-function", "local", "def tune(x): return x\nchoice = §tune§")
    put("future-function", "absent", "choice = §tune§\ndef tune(x): return x")
    put("named-class", "local", "class Grid:\n    rows = 3\nchoice = §Grid§")
    put("future-class", "absent", "choice = §Grid§\nclass Grid: pass")

    group = "fallback"
    put("builtin-direct", "builtin", "size = §len§")
    put("builtin-later", "builtin", "size = §sum§\nsum = 5")
    put("builtin-mask", "local", "list = 5\nsize = §list§")
    put("builtin-unmask", "builtin", "min = 3\ndel min\nsize = §min§")
    put("builtin-annotated", "builtin", "max: int\nsize = §max§")
    put("builtin-class", "builtin", "kind = §type§\nclass type: pass")
    put("initial-name", "local", "label = §__name__§")
    put("conditional-mask", "fallback", "from sketch import visible\nif visible: len = 1\nsize = §len§")
    put("conditional-delete", "fallback", "from sketch import visible\nabs = 1\nif visible: del abs\nn = §abs§")
    put("cleanup-builtin", "builtin", "try:\n    raise ValueError\nexcept ValueError as zip:\n    pass\nx = §zip§")

    group = "imports"
    put("whole", "local", "import sketch\npalette = §sketch§")
    put("dotted", "local", "import sheets.grid\npalette = §sheets§")
    put("unbound-member", "absent", "import sheets.grid\npalette = §grid§\ngrid = 7")
    put("aliased", "local", "import sheets.grid as book\npalette = §book§")
    put("unbound-root", "absent", "import sheets.grid as book\npalette = §sheets§\nsheets = 2")
    put("from-alias", "local", "from sheets import grid as chart\npalette = §chart§")
    put("from-original", "absent", "from sheets import grid as chart\npalette = §grid§\ngrid = 2")
    put("two-imports", "local", "import rows as a, columns as b\npalette = §a§")
    put("failed-import", "partial", "try:\n    import sheets\nexcept:\n    pass\npalette = §sheets§")

    group = "routes"
    flag = "from sketch import visible\n"
    put("one-arm", "partial", flag + "if visible: pitch = 2\nn = §pitch§")
    put("both", "local", flag + "if visible: pitch = 2\nelse: pitch = 3\nn = §pitch§")
    put("literal", "absent", "if False: pitch = 2\nn = §pitch§")
    put("earlier-load", "local", flag + "if visible: pitch = 2\nm = pitch\nn = §pitch§")
    put("paired", "absent", flag + "if visible: a = 1\nelse: b = 2\nn = a + §b§")
    put("short-circuit", "absent", "n = True and §margin§\nmargin = 2")
    put("erase-arm", "partial", flag + "ink = 3\nif visible: del ink\nn = §ink§")
    put("nonempty", "local", "for size in [1, 2]: line = size\nn = §line§")
    put("empty", "absent", "for size in []: line = size\nn = §line§")
    put("loop-else", "local", "for size in []: pass\nelse: line = 1\nn = §line§")
    put("loop-break", "partial", flag + "for size in (1,):\n    if visible: break\nelse: line = 1\nn = §line§")
    put("loop-head", "partial", flag + "while §visible§:\n    del visible")
    put("while-stop", "local", "while True:\n    line = 3\n    break\nn = §line§")
    put("except-load", "absent", "try:\n    import lines\nexcept:\n    n = §lines§")
    put("handler-cleanup", "absent", "try:\n    raise ValueError\nexcept ValueError as ink:\n    pass\nn = §ink§")
    put("finally", "partial", "try:\n    import lines\nfinally:\n    n = §lines§")
    put("context", "local", "from sketch import pad\nwith pad as grid:\n    n = §grid§")

    group = "guard"
    put("open-name", "guard", "n = §external_height§")
    put("open-guard", "guard", "if enabled: pitch = 3\nn = §pitch§")
    put("unspecified-metadata", "guard", "n = §__file__§")
    put("interactive", "guard", "n = §quit§\nquit = 2")
    put("dynamic", "guard", "globals()\nwidth = 3\nn = §width§")
    put("builtins", "guard", "__builtins__ = {}\nn = §int§")
    put("star", "guard", "from sketch import *\nline = 2\nn = §line§")
    put("indirect", "guard", "line = 2\nbox.line = 4\nn = §line§")
    put("callback", "guard", "line = 2\ndef change():\n    global line\n    del line\nchange()\nn = §line§")
    put("decorator", "guard", "@shade\ndef trim(x): pass\nn = §trim§")
    put("default", "guard", "def trim(x=read()): pass\nn = §trim§")
    put("class-effect", "guard", "class Unit:\n    rows = settings()\nn = §Unit§")
    put("function", "guard", "def trim(p): return §p§")
    put("class", "guard", "class Unit:\n    w = 2\n    n = §w§")
    put("lambda", "guard", "draw = lambda p: §p§")
    put("comprehension", "guard", "n = [§row§ for row in [1]]")
    put("attribute", "guard", "import sketch\nn = sketch.§size§")
    put("type", "guard", "n: §int§ = 2")
    put("assignment", "guard", "§pitch§ = 2")
    put("unreachable", "guard", "if False: n = §pitch§\npitch = 2")
    put("prior-absent", "guard", "n = tone\ntone = 2\nm = §tone§")
    put("delete-builtin", "guard", "del max\nn = §max§")
    put("skipped", "guard", "pitch = 2\nn = False and §pitch§")
    put("nontermination", "guard", "pitch = 2\nwhile True: pass\nn = §pitch§")
    put("no-exception", "guard", "try: pass\nexcept: n = §pitch§\npitch = 2")

    group = "budget"
    put("name-limit", "guard", "".join(f"tone{i}=2\n" for i in range(65)) + "n = §tone1§")
    put("read-limit", "guard", "ink=1\n" + "n=ink\n" * 128 + "n=§ink§")
    put("depth-limit", "guard", "ink=" + "(" * 50 + "3" + ")" * 50 + "\nn=§ink§")
    put("loop-limit", "guard", "for ink in [" + "2," * 33 + "]: pass\nn=§ink§")
    for count, label in ((6, "partial"), (7, "guard")):
        choices = "from sketch import " + ", ".join(f"c{i}" for i in range(count)) + "\n"
        steps = "".join(f"if c{i}: slot{i} = 2\n" for i in range(count))
        put(f"states-{count}", label, choices + steps + "n = §slot0§")
    return rows


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def inventory(rows):
    if (len({(r["source"], *r["span"]) for r in rows}) != len(rows)
            or len({r["key"] for r in rows}) != len(rows)):
        raise ValueError("duplicate selection")
    if sha256(encode(rows)).hexdigest() != FROZEN:
        raise ValueError("teaching witnesses changed")
    return dict(sha256=FROZEN, sites=len(rows),
                labels=Counter(r["outcome"] for r in rows), groups=Counter(r["group"] for r in rows))


def public(view, key, span):
    return view.at(pinned.FILE, *span, facts=key)


def read(source, row, key, query=public):
    from jstring import Inspector

    try:
        view = Inspector({pinned.FILE: source})
        answer = query(view, key, row["span"])
        if answer != query(view, key, row["span"]):
            return dict(status="unstable", reason="answer changed")
        item = answer["facts"][key]
        status, reason = pinned.classify(dict(answer, facts={"binding": item}), "binding", row)
        if key == LOOKUP and status in {"assigned", "missing", "mixed"}:
            evidence = item.get("evidence", [])
            if (row.get("scope", "module") != "module" or item.get("kind") != "module-bindings"
                    or item.get("scope") != "module"
                    or item.get("line") != row["line"] or item.get("conditional") is not True
                    or type(item.get("opaqueControl")) is not bool or not item.get("assumptions")
                    or not any(d.get("file") == pinned.FILE and d.get("role") == "read"
                               and d.get("byteOffset") == item.get("byteOffset") for d in evidence)):
                status, reason = "invalid", "incomplete read or environment evidence"
        return dict(status=status, reason=reason, evidence=item)
    except Exception as exc:
        return dict(status="error", reason=type(exc).__name__)


def grade(row, result, key):
    status = result["status"]
    if status not in {"assigned", "missing", "mixed", "unknown"}:
        return status
    item = result["evidence"]
    if row["status"] == "unknown":
        if status != "unknown":
            return "overclaim" if key == LOOKUP else "outside-new-scope"
        if key == LOOKUP and (item.get("complete") is not False or not item.get("reasons")
                              or item.get("sourceKinds") or item.get("evidence")):
            return "invalid"
        return "protected"
    if status == "unknown":
        return "missed"
    if status != row["status"]:
        return "false-assigned" if status == "assigned" else "different"
    if key != LOOKUP:
        return "lookup-only"
    if any(item.get(k) != row[k] for k in ("namespaceStatus", "sourceKinds")):
        return "wrong-source"
    return "conditional"


def run(key=LOOKUP, query=public):
    inputs = cases()
    frozen = inventory(inputs)
    rows = []
    for item in inputs:
        answer = read(item["source"], item, key, query)
        rows.append(dict(key=item["key"], outcome=item["outcome"], grade=grade(item, answer, key), **answer))
    return dict(inventory=frozen, key=key, rows=rows, grades=Counter(r["grade"] for r in rows))


def compare(directory, *, reverse=False, query=public):
    """Apply the frozen mypy selection and classifier. Keep each query separate."""
    snippets, manifest = pinned.load_fixture(directory)
    before = functions.compare(directory, reverse=reverse)
    older = pinned.evaluate(directory, expected_engine=before["engineSha256"], reverse=reverse)
    legacy = {k: v["rows"] for k, v in older["facts"].items()}
    selection = [r for r in manifest["lines"] if "span" in r]
    rows = []
    for i in (reversed(range(len(selection))) if reverse else range(len(selection))):
        spot = selection[i]
        module = read(snippets[spot["case"]], spot, LOOKUP, query)
        original = before["rows"][i]
        if any(r["fixtureLine"] != spot["fixtureLine"] or r["span"] != spot["span"]
               for r in (original, *(old[i] for old in legacy.values()))):
            raise ValueError("legacy selection changed")
        # Mixed scope aggregation routes only by the pre-existing lexical selector.
        # It never uses a prediction or the reference label to select a query.
        chosen = module if spot["scope"] == "module" else original
        rows.append(dict(original, status=chosen["status"], reason=chosen["reason"],
                         evidence=chosen.get("evidence"), conditional=chosen.get("evidence", {}).get("conditional"),
                         previous=original, module=module, legacy={k: v[i]["status"] for k, v in legacy.items()}))
    rows.sort(key=lambda r: r["fixtureLine"])
    if functions._start()[1] != before["engineSha256"]:
        raise ValueError("engine changed")
    observations = [dict(r, status=r["module"]["status"], reason=r["module"]["reason"]) for r in rows]
    target = [r for r in rows if r["label"] in ("possibly-undefined", "used-before-def")]
    delta = Counter(r["previous"]["status"] + " -> " + r["status"] for r in target)
    return dict(engineSha256=before["engineSha256"], manifestSha256=manifest["sha256"],
                previousSha256=before["rowsSha256"], legacySha256={k: v["rowsSha256"]
                                                                 for k, v in older["facts"].items()},
                rowsSha256=sha256(encode(rows)).hexdigest(), rows=rows, targetTransitions=delta,
                module=pinned.summarize(observations, manifest["cases"])["labels"],
                combined=pinned.summarize(rows, manifest["cases"])["labels"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "binding", "binding_paths", LOOKUP, "compare"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        rows = cases()
        report = dict(inventory=inventory(rows), rows=rows)
    elif args.mode == "compare":
        if not args.fixture:
            parser.error("compare requires --fixture")
        report = compare(args.fixture, reverse=args.reverse)
    else:
        report = run(args.mode)
    with args.output.open("xb") as out:
        out.write(encode(report))
    print(json.dumps({k: v for k, v in report.items() if k not in {"rows", "module", "combined"}}, sort_keys=True))
    if args.verify and report["rows"] != json.loads(args.verify.read_bytes())["rows"]:
        raise ValueError("row answers differ")


if __name__ == "__main__":
    main()
