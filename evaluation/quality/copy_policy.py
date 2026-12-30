"""Independent declaration and external policy labels for tiny C++23 art classes."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


FILE = "Colors.cpp"
AXES = ("copyConstructor", "copyAssignment")
AUTO = ("implicit", "defaulted")
EXPLICIT = ("defaulted", "defaulted")
DISABLED = ("deleted", "deleted")
BODY = ("handwritten", "handwritten")
BY_MOVE = ("implicit", "deleted")
CONST_DEFAULT = ("defaulted", "deleted")
DECLARED = ("declared", "unknown")
ORDINARY = (AUTO, EXPLICIT)
WRITTEN = (BODY, DISABLED)
BLOCKED = (BY_MOVE, CONST_DEFAULT, DISABLED)
PROFILES = (("ordinary", ORDINARY, ORDINARY), ("written", WRITTEN, WRITTEN),
            ("blocked", BLOCKED, BLOCKED), ("split", ORDINARY, BLOCKED))
# Each row is an independent expectation before applying the const-pointer
# constraint. Explicit moves do not delete a user-declared defaulted copy.
SHAPES = (
    ("implicit", AUTO, AUTO, ()),
    ("defaults", EXPLICIT, EXPLICIT, ()),
    ("bodies", BODY, BODY, ()),
    ("deleted", DISABLED, DISABLED, ()),
    ("mixed", EXPLICIT, DISABLED, ()),
    ("one-body", BODY, AUTO, ()),
    ("moving", BY_MOVE, BY_MOVE, (("move-constructor", "defaulted"),)),
    ("no-move", BY_MOVE, BY_MOVE, (("move-assignment", "deleted"),)),
    ("explicit-and-move", EXPLICIT, BY_MOVE, (("move-constructor", "handwritten"),)),
    ("body-and-move", BY_MOVE, BODY, (("move-assignment", "declared"),)),
    ("all-forms", DISABLED, DISABLED, (("move-constructor", "defaulted"), ("move-assignment", "defaulted"))),
    ("moves-with-copies", EXPLICIT, EXPLICIT, (("move-constructor", "deleted"), ("move-assignment", "deleted"))),
)
FIELDS = (("one", "int *stroke = nullptr;", ("stroke",)),
          ("const", "int *const stroke = nullptr;", ("stroke",)),
          ("two", "int *stroke = nullptr, *fill = nullptr;", ("stroke", "fill")))


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def _at(text, token, *, last=False):
    raw, s = text.encode(), token.encode()
    lo = raw.rindex(s) if last else raw.index(s)
    return dict(file=FILE, line=1 + raw[:lo].count(b"\n"), byteOffset=dict(start=lo, end=lo + len(s)))


def _spelling(kind, form):
    if form == "implicit":
        return ""
    assign = kind in ("copyAssignment", "move-assignment")
    param = "Paint&&" if kind.startswith("move-") else "const Paint&"
    method = ("Paint& operator=" if assign else "Paint") + "(" + param + ")"
    return method + {"deleted": " = delete;", "defaulted": " = default;", "declared": ";",
                     "handwritten": " { return *this; }" if assign else " {}"}[form]


def _case(shape, field, profile, control=""):
    family, ctor, assign, moves = shape
    layout, declaration, names = field
    label, c, a = profile
    if layout == "const":
        assign = {AUTO: BY_MOVE, EXPLICIT: CONST_DEFAULT}.get(assign, assign)
    ordinary = dict(zip(AXES, (ctor, assign), strict=True))
    written = {k: _spelling(k, x[0]) for k, x in ordinary.items()}
    explicit_moves = [(key, form, _spelling(key, form)) for key, form in moves]
    members = [declaration, "static int *master;", "int level = 0;", *filter(bool, written.values()),
               *(text for _, _, text in explicit_moves)]
    opening = "class Paint {\npublic:\n  " if layout == "two" else "struct Paint {\n  "
    record = opening + "\n  ".join(members) + "\n}"
    before = "// 色板\n"
    if control == "template":
        before += "template<class T>\n"
    if control == "base":
        before += "struct Palette {};\n"
        record = record.replace("Paint {", "Paint : Palette {")
    if control == "alias":
        before += "using Tint = int;\n"
        record = record.replace("int *stroke", "Tint *stroke")
    if control == "other-class":
        before += "struct Pigment {int *marker;};\n"
    source = before + record + ";\n"
    selected = _at(source, record if layout == "two" else "Paint")
    def where(text):
        return _at(source, text)
    rules, checks = [], []
    for name in names:
        if name == "fill" and label == "split":
            # A contract can intentionally cover only some pointer fields.
            continue
        rules.append(dict(member=where(name), constructor=c, assignment=a))
        checks.append(dict(member=where(name), copyConstructor=ctor in c, copyAssignment=assign in a))
    if control in {"static", "scalar", "other-class"}:
        rules[0]["member"] = where({"static": "master", "scalar": "level", "other-class": "marker"}[control])
    elif control == "duplicate":
        rules.append(rules[0])
    elif control == "bad-pair":
        rules[0]["assignment"] = (("implicit", "handwritten"),)
    elif control == "empty-axis":
        rules[0]["constructor"] = ()
    elif control == "empty":
        rules = []
    elif control == "conflict":
        rules[1]["assignment"] = WRITTEN
    elif control == "excess":
        rules *= 33
    unsupported = control in {"base", "template", "alias"}
    actual = None
    if not unsupported:
        actual = dict(record=where(record), pointers=[dict(**where(t), declaration=where(declaration)) for t in names])
        for key, (form, status) in ordinary.items():
            actual[key] = dict(form=form, status=status, site=where(written[key]) if written[key] else None)
    observed_moves = None if unsupported else [
        dict(kind=key, form=form, site=where(text)) for key, form, text in explicit_moves]
    passed = all(row[k] for row in checks for k in AXES)
    verdict = "unknown" if control else "meets" if passed else "deviates"
    identity = control or "/".join((family, layout, label))
    return dict(id=identity, source=source, selected=selected, control=control, rules=rules,
                label=dict(verdict=verdict, checks=[] if control else checks, actual=actual, moves=observed_moves))


def panel():
    rows = [_case(s, f, p) for s in SHAPES for f in FIELDS for p in PROFILES]
    for control in ("absent", "static", "scalar", "duplicate", "bad-pair", "empty-axis", "empty", "conflict",
                    "wrong-file", "other-class", "stale-member", "stale-class", "excess", "base", "template", "alias"):
        rows.append(_case(SHAPES[0], FIELDS[2 if control == "conflict" else 0], PROFILES[0], control))
    for key, ctor, assign in (("declared-ctor", DECLARED, AUTO), ("declared-assignment", EXPLICIT, DECLARED)):
        rows.append(_case((key, ctor, assign, ()), FIELDS[0], PROFILES[1], key))
    return rows


def _prepare(files, point, item, baseline):
    from jstring import Inspector
    from jstring.structure import enclosing

    view = Inspector(files)
    file, offset = point["file"], point["byteOffset"]
    begin, end = offset["start"], offset["end"]
    if baseline:
        return lambda: view.at(file, begin, end, facts="copy_members")["facts"]["copy_members"]
    from jstring.copy_policy import CopyPolicy, CopyRequirement, describe

    def at(v, p):
        span = p["byteOffset"]
        return v.evaluator.exact_node(p["file"], span["start"], span["end"])

    node = at(view, point)
    unit = view._unit(enclosing(node), "cpp")
    flow = view._ensure_flow()
    contract = None
    if item and item["control"] != "absent":
        control = item["control"]
        other = Inspector(files) if control.startswith("stale-") else view
        identity = at(other, point) if control == "stale-class" else node
        rules = tuple(CopyRequirement(at(other if control == "stale-member" else view, row["member"]),
                                     row["constructor"], row["assignment"]) for row in item["rules"])
        contract = CopyPolicy("other.cpp" if control == "wrong-file" else file, identity, rules)
    return lambda: describe(flow, file, node, unit, contract=contract)


def _structure(fact):
    if not fact.get("record"):
        return None
    result = dict(record=fact["record"], pointers=fact["pointers"])
    for axis in AXES:
        result[axis] = {key: fact[axis][key] for key in ("form", "status", "site")}
    return result


def score(label, fact, baseline=False):
    raw = fact if baseline else fact.get("declarations", {})
    correct = (_structure(raw) == label["actual"] and raw.get("kind") == "copy-members")
    if baseline:
        return dict(structure=correct, suppliedPolicy="verdict" in raw)
    expected = label["verdict"]
    settled = expected != "unknown"
    checks = fact.get("checks", [])
    verdict = fact.get("verdict")
    valid = (fact.get("kind") == "copy-policy" and fact.get("complete") is settled
             and type(fact.get("reasons")) is list and bool(fact["reasons"]) != settled)
    moves = fact.get("explicitMoves") == label["moves"] and "explicitMoves" in fact
    exact = (correct and valid and moves and verdict == expected and checks == label["checks"])
    return dict(structure=correct, moves=moves, strict=exact, verdict=verdict == expected,
                overclaim=not settled and (verdict in {"meets", "deviates"} or bool(checks)))


def run(*, baseline=False, reverse=False, timings=False):
    items = panel()
    totals, decisions = Counter(), {}
    for item in reversed(items) if reverse else items:
        begin = perf_counter_ns() if timings else 0
        query = _prepare({FILE: item["source"]}, item["selected"], item, baseline)
        fact = query()
        mid = perf_counter_ns() if timings else 0
        repeat = query()
        end = perf_counter_ns() if timings else 0
        if fact != repeat:
            raise ValueError("unstable repeated response")
        points = score(item["label"], fact, baseline)
        row = dict(fact=fact, score=points)
        if timings:
            row.update(firstNs=mid - begin, repeatNs=end - mid)
        decisions[item["id"]] = row
        totals.update(points)
    return dict(manifest=sha256(encode(items)).hexdigest(), expected=dict(Counter(
        item["label"]["verdict"] for item in items)), total=len(items), totals=dict(totals), rows=decisions)


def external(raw):
    """Only the independent member sites already attached to the LLVM inventory."""
    from . import public_cpp_members as prior

    inputs, labels, inventory = prior.freeze(raw)
    if tuple(map(prior.digest, (inputs, labels, inventory))) != (prior.INPUTS, prior.LABELS, prior.INVENTORY):
        raise ValueError("different external inventory")
    text = prior.sources(raw)
    outcomes = {}
    for mode, sources in (("original", text), ("masked", {k: prior._blind(v) for k, v in text.items()})):
        stats = Counter()
        for q, y in zip(inputs, labels, strict=True):
            query = _prepare({q["file"]: sources[q["file"]]}, q, None, False)
            report = query()
            if report != query():
                raise ValueError("unstable declaration response")
            stats["total"] += 1
            stats["noPolicy"] += int(report["verdict"] == "unknown" and not report["complete"]
                                     and not report["checks"] and bool(report["reasons"]))
            fact = report["declarations"]
            if y["shape"] != "ordinary":
                stats["outside"] += 1
                stats["retained"] += int(fact["record"] is None and report["explicitMoves"] is None)
                continue
            stats["ordinary"] += 1
            stats["recordSites"] += int(fact["record"] == y["record"])
            for key in AXES:
                expected = y["members"].get(key, dict(form="implicit", site=None))
                stats["copyAxes"] += 1
                stats["copyExact"] += int({k: fact[key][k] for k in expected} == expected)
            moves = []
            for key, kind in (("moveCtor", "move-constructor"), ("moveAssign", "move-assignment")):
                if key in y["members"]:
                    moves.append(dict(kind=kind, **y["members"][key]))
            moves.sort(key=lambda r: r["site"]["byteOffset"]["start"])
            stats["moveLists"] += 1
            stats["moveListExact"] += int(report["explicitMoves"] == moves)
            stats["declaredMoves"] += len(moves)
            stats["moveSites"] += sum(m in (report["explicitMoves"] or []) for m in moves)
        outcomes[mode] = dict(stats)
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--timings", action="store_true")
    parser.add_argument("--external", type=Path)
    parser.add_argument("--manifest", action="store_true")
    args = parser.parse_args()
    if args.manifest:
        result = panel()
    elif args.external:
        result = external(args.external)
    else:
        result = run(baseline=args.baseline, reverse=args.reverse, timings=args.timings)
    print(encode(result).decode(), end="")


if __name__ == "__main__":
    main()
