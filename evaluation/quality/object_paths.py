"""Offline Java identity checks. No generated or upstream Java program is run."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from math import ceil
from pathlib import Path
from time import perf_counter_ns

from . import local_identity, pointer_bench
from .public_python_bindings import engine_digest
from .public_sql_lint import _digest, _save


BASELINE = "155ae25121c718f2f9a6d940e75f36a3ee3aa4a86efbe9aa4c1e357942d67e7c"
FROZEN = "bb9189d79fcd8fabf0bcbe6c1d0980e5177504988fd5e4cd16eb512b8fd0b453"
FACT = "object_paths"
FILE = "grid/Panel.java"
TILE = "grid/Tile.java"
SITE = "show(left,right)"
SHAPE = """package grid;
class Tile {
    Ink item = new Ink();
    Tile() {}
    Tile(Ink ink) { this.item=ink; }
    Ink read() { return item; }
    void paint(Ink ink) { this.item=ink; }
}
"""


def _point(code, name):
    start = code.encode().index(name.encode())
    return dict(start=start, end=start + len(name.encode()))


def _verdict(paths):
    # None denotes a non-object or an unproved reference. A statement with
    # no reaching valuations cannot justify a vacuous universal claim.
    flags = set(paths)
    if not flags or None in flags:
        return "unknown"
    if len(flags) == 2:
        return "may"
    return "must" if True in flags else "distinct"


def _case(key, body, paths, *, group="control", tile=SHAPE, methods="", extra="", files=None):
    code = ("// 画板\npackage grid;\nclass Panel {\n"
            "    static void show(Ink x, Ink y) {}\n"
            "    static void copy(Tile from, Tile to) { to.item=from.item; }\n"
            f"    {methods}\n"
            f"    static void draw(boolean gate,boolean pick{extra}) {{\n"
            "        Ink warm=new Ink(), cool=new Ink();\n"
            f"        {body}\n        {SITE};\n    }}\n}}\n")
    sources = {FILE: code, "grid/Ink.java": "package grid; class Ink {}\n"}
    if tile:
        sources[TILE] = tile
    sources.update(files or {})
    spans = {}
    for keyname in ("left", "right", "gate", "pick"):
        spans[keyname] = _point(code, keyname)
    return dict(key=key, group=group, sources=sources, span=list(_point(code, SITE).values()),
                declarations=spans, expected=_verdict(paths.values()), paths=sorted(paths.items()))


def _matrix():
    # A finite, purely mathematical store: two holder indices and immutable
    # colour tokens. Only the designated cell is replaced on each valuation.
    setup = (
        ("new Tile(warm)", "new Tile(cool)", (0, 1), ("w", "c")),
        ("new Tile(warm)", "new Tile(warm)", (0, 1), ("w", "w")),
        ("new Tile(warm)", "first", (0, 0), ("w",)),
        ("new Tile()", "new Tile()", (0, 1), ("f", "s")),
    )
    writes = ("selected.item=warm;", "selected.paint(new Ink());",
              "copy(pick ? first : second, selected);", "selected.paint(selected.read());")
    reads = ("warm", "old", "pick ? first.item : second.item", "gate ? second.item : first.item",
             "gate ? first.read() : second.read()")
    for i, j, k in product(range(len(setup)), range(len(writes)), range(len(reads))):
        left, right, cells, colours = setup[i]
        body = (f"Tile first={left}, second={right}; Ink old=first.item; Tile selected; "
                "if(gate) selected=first; else selected=second; "
                f"{writes[j]} Ink left=selected.read(); Ink right={reads[k]};")
        paths = {}
        for mask in range(4):
            chosen = 0 if mask & 1 else 1
            source = 0 if mask & 2 else 1
            active = cells[chosen]
            fresh = ("w", "n", colours[cells[source]], colours[active])[j]
            updated = tuple(fresh if cell == active else old for cell, old in enumerate(colours))
            other = ("w", colours[0], updated[cells[source]], updated[cells[1 - chosen]],
                     updated[cells[chosen]])[k]
            paths[mask] = updated[active] == other
        yield _case(f"store-{i}-{j}-{k}", body, paths, group="field")


def _all(flag):
    return dict.fromkeys(range(4), flag)


def _controls():
    always, never = _all(True), _all(False)
    maker = "static Tile fresh(){ return new Tile(); }"
    yield _case("fresh-contexts", "Ink left=fresh().item, right=fresh().item;", never, methods=maker)
    yield _case("fresh-reused", "Tile t=fresh(); Ink left=t.item,right=t.read();", always, methods=maker)
    yield _case("repeated-test", "Ink left=gate?warm:cool, right=!gate?cool:warm;", always)
    yield _case("complement", "Ink left=gate?warm:cool, right=gate?cool:warm;", never)
    yield _case("flip", "Ink left=gate?warm:cool; gate=!gate; Ink right=gate?warm:cool;", never)
    yield _case("joined", "Ink left=gate?warm:cool, right=pick?warm:cool;",
                {0: True, 1: False, 2: False, 3: True})
    yield _case("early", "if(gate) return; Ink left=gate?cool:warm,right=warm;", {0: True, 2: True})
    yield _case("nested", "Tile t=new Tile(warm); Ink left=t.item; t.paint(cool); "
                "Ink right=t.item;", never)
    yield _case("parameter-order", "Tile t=new Tile(cool); Ink left=choose(t,warm),right=warm;",
                always, methods="static Ink choose(Tile t, Ink i){t.item=i; return t.item;}")
    yield _case("same-parameter", "Tile t=new Tile(cool); copy(t,t); Ink left=t.read(),right=cool;", always)
    yield _case("read-first", "Tile a=new Tile(warm),b=new Tile(cool); Ink left=a.read(); "
                "a=b; Ink right=a.read();", never)
    yield _case("nested-bool", "Ink left=(gate && !pick)?warm:cool; Ink right=(!gate || pick)?cool:warm;",
                always)
    unknown = _all(None)
    closed = "Tile t=new Tile(); Ink left=t.item,right=warm;"
    yield _case("missing", closed, unknown, tile=None)
    yield _case("duplicate", closed, unknown, files={"grid/Other.java": SHAPE})
    yield _case("unparsed", closed, unknown, files={"grid/Other.java": "package grid; class Tile {"})
    yield _case("external", "Ink left=Palette.get(),right=warm;", unknown)
    yield _case("external-effect", "Tile t=new Tile(warm); Palette.repaint(t); Ink left=t.item,right=warm;",
                unknown)
    yield _case("argument", "Ink left=guest,right=warm;", unknown, extra=",Ink guest")
    yield _case("null", "Ink left=new Tile(null).item,right=warm;", unknown)
    yield _case("partial-null", "Ink left=gate?warm:null,right=warm;", unknown)
    yield _case("empty", "if(true) return; Ink left=warm,right=warm;", {})
    yield _case("loop", "Ink left=warm,right=cool; while(gate){left=cool;gate=false;}", unknown)
    yield _case("exception", "Ink left=warm,right=cool; try {left=cool;} finally {right=warm;}", unknown)
    yield _case("recursive", "Ink left=next(warm),right=warm;", unknown,
                methods="static Ink next(Ink ink){return next(ink);}")
    yield _case("self-init", closed, unknown,
                tile="package grid; class Tile { Tile peer=new Tile(); Ink item=new Ink(); }")
    yield _case("parent", closed, unknown,
                tile="package grid; class Tint { Ink item=new Ink(); } class Tile extends Tint {}")
    yield _case("static", closed, unknown, tile="package grid; class Tile { static Ink item=new Ink(); }")
    yield _case("initializer", closed, unknown,
                tile="package grid; class Tile { Ink item; {item=new Ink();} }")
    yield _case("open-receiver", "Ink left=guest.read(),right=warm;", unknown, extra=",Tile guest")


def _history():
    body = "Tile t=new Tile(warm); t.paint(cool); Ink left=t.read(),right=warm;"
    for key, assignment, paths in (
            ("first", "this.item=ink;", _all(False)), ("unrelated", "this.item=ink;", _all(False)),
            ("preserve", "", _all(True)), ("replace", "this.item=new Ink();", _all(False)),
            ("remove", None, _all(None)), ("restore", "this.item=ink;", _all(False))):
        tile = None if assignment is None else SHAPE.replace(
            "paint(Ink ink) { this.item=ink;", "paint(Ink ink) { " + assignment)
        noise = {"grid/Mark.java": "package grid; class Mark {}"} if key == "unrelated" else {}
        yield _case(key, body, paths, tile=tile, group="edit", files=noise)


def inventory():
    rows = [*_matrix(), *_controls()]
    history = list(_history())
    if (len({r["key"] for r in rows}) != len(rows) or len({_digest(r["sources"]) for r in rows}) != len(rows)
            or _digest([rows, history]) != FROZEN):
        raise ValueError("independent inputs changed or repeated")
    return dict(sha256=FROZEN, rows=rows, history=history)


def _query(view, file, span, mode):
    from jstring.inspection import FACTS
    if mode in FACTS:
        return view.at(file, *span, facts=mode)["facts"][mode]
    from jstring.object_paths import describe
    from jstring.structure import enclosing
    node = view.evaluator.exact_node(file, *span)
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), "java"))


def _pair(fact, mode):
    if not fact.get("complete"):
        return "unknown", []
    if fact.get("point") != "after-statement":
        return "misaligned", []
    visible = [v for v in fact["variables"] if v["visible"]]
    pair = []
    for name in ("left", "right"):
        found = [v for v in visible if v["name"] == name]
        if len(found) != 1:
            return "unmatched", []
        pair.append(found[0])
    if any(v["unknown"] or not v["objects"] or v.get("other") for v in pair):
        return "unknown", pair
    ids = {v["id"] for v in pair}
    labels = [p["relation"] for p in fact["pairs"] if {p["left"], p["right"]} == ids]
    if mode == "aliases" and not labels and set(pair[0]["objects"]).isdisjoint(pair[1]["objects"]):
        return "distinct", pair
    return (labels[0] if len(ids) == 2 and len(labels) == 1 else "invalid-pair"), pair


def _proof(row, fact, pair):
    expected = row["declarations"]
    if any(v["declaration"]["byteOffset"] != expected[v["name"]] for v in pair):
        return False
    if [i["byteOffset"] for i in fact["inputFlags"]] != [expected["gate"], expected["pick"]]:
        return False
    objects = {}
    for item in fact["allocations"]:
        loc = item["byteOffset"]
        raw = row["sources"][item["file"]].encode()
        if not raw[loc["start"]:loc["end"]].startswith(b"new "):
            return False
        objects[item["id"]] = _digest([item["file"], loc, item["context"]])
    if len(set(objects.values())) != len(fact["allocations"]):
        return False
    indices = [fact["variables"].index(v) for v in pair]
    paths, sets = {}, [set(), set()]
    for path in fact["paths"]:
        ids = [path["objects"][i] for i in indices]
        if path["mask"] in paths or not all(type(i) is int and i in objects for i in ids):
            return False
        paths[path["mask"]] = ids[0] == ids[1]
        for evidence, index in zip(sets, ids, strict=True):
            evidence.add(index)
    return (_digest(sorted(paths.items())) == _digest(row["paths"])
            and all(sorted(s) == v["objects"] for s, v in zip(sets, pair, strict=True)))


def classify(row, fact, mode=FACT):
    outcome, pair = _pair(fact, mode)
    if mode == FACT:
        if (fact.get("kind") != "object-paths" or fact.get("point") != "after-statement"
                or fact.get("byteOffset") != dict(zip(("start", "end"), row["span"], strict=True))):
            return "misaligned", "misaligned"
        if fact.get("complete") is False:
            if not fact.get("reasons") or any(fact.get(k) for k in ("variables", "pairs", "allocations", "paths")):
                return outcome, "invalid-unknown"
        elif fact.get("complete") is not True or fact.get("reasons") or not fact.get("assumptions"):
            return outcome, "invalid-result"
        elif outcome == "unknown" and len(pair) == 2:
            ids = {v["id"] for v in pair}
            if [p["relation"] for p in fact["pairs"] if {p["left"], p["right"]} == ids] != ["unknown"]:
                return outcome, "invalid-unknown"
        elif outcome in {"must", "may", "distinct"} and not _proof(row, fact, pair):
            return outcome, "evidence-mismatch"
    expected = row["expected"]
    if outcome == expected:
        grade = "protected" if outcome == "unknown" else "exact"
    elif outcome == "unknown":
        grade = "missed"
    elif outcome not in {"must", "may", "distinct"}:
        grade = outcome
    elif expected == "unknown":
        grade = "overclaim"
    else:
        grade = "broad" if outcome == "may" else "wrong-definite"
    return outcome, grade


def _times(samples):
    result = {}
    for key, values in samples.items():
        values = sorted(values)
        n = len(values)
        result[key] = dict(n=n, ms=round(sum(values) / 1e6, 3),
                           p50us=round(values[ceil(n * .5) - 1] / 1000, 1),
                           p95us=round(values[ceil(n * .95) - 1] / 1000, 1))
    return result


def measure(mode=FACT, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    digest = engine_digest(root)
    if mode != FACT and digest != BASELINE:
        raise ValueError("legacy baseline changed")
    fixed = inventory()
    samples = {}

    def run(row, before=None, *, edit=False):
        group = "independent" if not edit else ("updated" if before else "edit-cold")
        record = dict(key=row["key"], expected=row["expected"])
        view = None
        try:
            start = perf_counter_ns()
            view = before.updated(row["sources"]) if before else jstring.Inspector(row["sources"])
            fact = _query(view, FILE, row["span"], mode)
            samples.setdefault(group, []).append(perf_counter_ns() - start)
            record["fact"] = deepcopy(fact)
            start = perf_counter_ns()
            again = _query(view, FILE, row["span"], mode)
            samples.setdefault(group + "-repeat", []).append(perf_counter_ns() - start)
            prediction, grade = classify(row, record["fact"], mode)
            record.update(prediction=prediction, grade=grade if again == record["fact"] else "unstable")
        except Exception as exc:
            record.update(prediction="error", grade="error", error=type(exc).__name__)
        return view, record

    data = fixed["rows"][::-1] if reverse else fixed["rows"]
    rows = sorted((run(row)[1] for row in data), key=lambda r: r["key"])
    previous, saved, history = None, [], []
    for row in fixed["history"]:
        previous, result = run(row, previous, edit=True)
        result["coldEqual"] = result == run(row, edit=True)[1] if saved else None
        saved.append((row, previous, result))
        history.append(result)
    for row, view, result in saved:
        try:
            result["unchanged"] = result["fact"] == _query(view, FILE, row["span"], mode)
        except Exception:
            result["unchanged"] = False
    if engine_digest(root) != digest:
        raise ValueError("engine changed")
    return dict(engineSha256=digest, inputsSha256=FROZEN, mode=mode, reverse=reverse,
                matrix=Counter(r["expected"] + "/" + r["prediction"] for r in rows),
                grades=Counter(r["grade"] for r in rows), historyGrades=Counter(r["grade"] for r in history),
                unchanged=sum(r["unchanged"] for r in history),
                equivalent=sum(r["coldEqual"] is True for r in history),
                responseSha256=_digest([rows, history]), rows=rows, history=history, times=_times(samples))


def replay(directory, reverse=False):
    """Re-use all upstream positions and both original predictions without editing their protocol."""
    import jstring
    root = Path(jstring.__file__).parent
    digest = engine_digest(root)
    files, inventory = pointer_bench.verified(directory)
    previous = local_identity.evaluate(directory)
    helpers = {path: files[path] for path in sorted(pointer_bench.HELPERS)}
    samples, reports = {}, {}
    indices = sorted({r["case"] for r in previous["rows"]}, reverse=reverse)
    for i in indices:
        case = inventory["cases"][i]
        file = case["file"]
        try:
            start = perf_counter_ns()
            view = jstring.Inspector({file: files[file], **helpers})
            fact = _query(view, file, case["span"], FACT)
            samples.setdefault("first", []).append(perf_counter_ns() - start)
            reports[i] = deepcopy(fact)
            start = perf_counter_ns()
            repeat = _query(view, file, case["span"], FACT)
            samples.setdefault("repeat", []).append(perf_counter_ns() - start)
            if reports[i] != repeat:
                reports[i] = {"error": "unstable"}
        except Exception as exc:
            reports[i] = {"error": type(exc).__name__}
    rows = []
    for old in previous["rows"]:
        case, fact = inventory["cases"][old["case"]], reports[old["case"]]
        peer = case["peers"][old["pair"]]
        try:
            new = "error" if "error" in fact else local_identity.prediction(fact, case["target"], peer["peer"])
        except (KeyError, TypeError, ValueError):
            new = "error"
        prior = old["combined"]
        conflict = old["conflict"] or {prior, new} == {"alias", "distinct"}
        answer = "unknown" if conflict else local_identity.combine(prior, new)
        rows.append(dict(old, object_paths=new, reconciled=answer, conflictAny=conflict,
                         lost=prior == old["expected"] != answer,
                         gained=prior == "unknown" and answer == old["expected"]))
    if (len(rows) != 74 or len(reports) != 33 or sum(previous["inapplicable"].values()) != 46
            or engine_digest(root) != digest):
        raise ValueError("changed replay denominator or engine")
    keys = ("aliases", "identities", "combined", FACT, "reconciled")
    return dict(engineSha256=digest, inventorySha256=pointer_bench.INVENTORY_HASH,
                inputsSha256=pointer_bench.INPUT_HASH, reverse=reverse, inapplicable=previous["inapplicable"],
                matrix={key: Counter(r["expected"] + "/" + r[key] for r in rows) for key in keys},
                conflicts=sum(r["conflictAny"] for r in rows), gained=sum(r["gained"] for r in rows),
                lost=sum(r["lost"] for r in rows), responseSha256=_digest([rows, reports]),
                times=_times(samples), rows=rows, reports=reports)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "aliases", "identities", FACT, "replay"))
    cli.add_argument("--directory", type=Path)
    cli.add_argument("--reverse", action="store_true")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.mode == "freeze":
        result = inventory()
    elif args.mode == "replay":
        if not args.directory:
            cli.error("--directory required for upstream replay")
        result = replay(args.directory, args.reverse)
    else:
        result = measure(args.mode, args.reverse)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"reports", "rows", "history"}},
                     sort_keys=True))


if __name__ == "__main__":
    main()
