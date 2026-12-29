"""Register and audit C++ declaration facts without compiling the source strings."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns


INPUTS = "22f4cffbaf5b9507bde2cd4c0cccd7234a8e83dadea029a1415c3c943bf51490"
LABELS = "9b54f7f70c8b3069805babd25d9bc88dcb4598a070b97d2258240f941e298769"
BASE = "d1fea9f2ec0d03d371e4334e47861efd8749de62875949b70eeee5071775451c"
FILE = "Swatches.cpp"
ASSUMPTIONS = ["C++23 declaration rules", "standalone source without external preprocessing"]
_FORMS = ("implicit", "defaulted", "deleted", "handwritten")
_MATRIX = (
    ("int *tip = nullptr;", ("tip",), ()),
    ("const int *tint = nullptr;", ("tint",), ()),
    ("int *const fixed = nullptr;", ("fixed",), (("const-member", "fixed"),)),
    ("int weight = 0;", (), ()),
    ("static int *sample;", (), ()),
)
_MOVES = (
    ("move-constructor", "Chip(Chip&&) = delete;"),
    ("move-assignment", "Chip& operator=(Chip&&) = default;"),
)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _site(prefix, text):
    start = len(prefix.encode())
    return dict(file=FILE, line=prefix.count("\n") + 1, byteOffset=dict(start=start, end=start + len(text.encode())))


def _member(form, site, moves, blockers):
    # Independent declaration table. A move removes the implicit path
    # before any defaulted member checks. Explicit defaults keep that path.
    if form == "implicit" and moves:
        status, causes = "deleted", moves
    elif form in {"implicit", "defaulted"}:
        status, causes = ("deleted" if blockers else "defaulted"), blockers
    else:
        status, causes = {"deleted": "deleted", "handwritten": "handwritten",
                          "declared": "unknown", "unknown": "unknown"}[form], []
    return dict(form=form, status=status, site=site, causes=causes)


def _spelling(form, assignment):
    if form == "implicit":
        return ""
    signature = "Chip& operator=(const Chip&)" if assignment else "Chip(const Chip&)"
    tails = {"defaulted": " = default;", "deleted": " = delete;", "declared": ";",
             "handwritten": " { return *this; }" if assignment else " {}"}
    return signature + tails[form]


def _build(fields, ctor="implicit", assign="implicit", moves=(), *, group="matrix",
           extra="", header="struct", select_name=False, spells=None):
    comment = "// 色板\n"
    prefix = comment + header + " Chip {\n" + ("public:\n" if header == "class" else "")
    pointers, blocked, triggers = [], [], []
    for decl, names, obstacles in fields:
        before = prefix + "  "
        full = _site(before, decl)

        def place(name):
            _require(decl.count(name) == 1, "ambiguous marker")
            return _site(before + decl.split(name)[0], name)

        pointers.extend(dict(**place(name), declaration=full) for name in names)
        blocked.extend(dict(kind=kind, **place(name)) for kind, name in obstacles)
        prefix = before + decl + "\n"
    if extra:
        prefix += "  " + extra + "\n"
    for kind, text in moves:
        triggers.append(dict(kind=kind, **_site(prefix + "  ", text)))
        prefix += "  " + text + "\n"
    sites = []
    for text in spells or (_spelling(ctor, False), _spelling(assign, True)):
        sites.append(_site(prefix + "  ", text) if text else None)
        if text:
            prefix += "  " + text + "\n"
    source = prefix + "};\n"
    record = _site(comment, source[len(comment):-2])
    selected = _site(comment + header + " ", "Chip") if select_name else record
    c = _member(ctor, sites[0], triggers, [b for b in blocked if b["kind"] == "rvalue-reference-member"])
    a = _member(assign, sites[1], triggers, blocked)
    complete = "unknown" not in {c["status"], a["status"]}
    return (dict(source=source, **selected),
            dict(group=group, complete=complete, **selected, record=record, pointers=pointers,
                 copyConstructor=c, copyAssignment=a, assumptions=ASSUMPTIONS))


def _additional():
    for fields in (
        [("int *left, middle, *right;", ("left", "right"), ())],
        [("int **tip;", ("tip",), ())],
        [("Chip *peer;", ("peer",), ())],
        [("int *pen{};", ("pen",), ()), ("int const step = 2;", (), (("const-member", "step"),))],
        [("int &origin;", (), (("reference-member", "origin"),))],
        [("int &&edge;", (), (("rvalue-reference-member", "edge"),))],
        [("int *tip;", ("tip",), ()), ("int &&edge;", (), (("rvalue-reference-member", "edge"),)),
         ("int &start;", (), (("reference-member", "start"),))],
        [("int *const *tip;", ("tip",), ())],
        [("inline static int *shared = nullptr;", (), ()), ("mutable int *tip;", ("tip",), ())],
    ):
        yield _build(fields, group="fields")
    for extra in ("Chip() = default;", "Chip(int);", "Chip& operator=(int);",
                  "int *shade() const;", "virtual ~Chip() = default;", "~Chip() {}",
                  "Chip(const Chip&, int);", "Chip(Chip *other);"):
        yield _build([_MATRIX[0]], extra=extra, group="other-declaration", select_name=True)
    for ctor, assignment in (("declared", "declared"), ("declared", "deleted"), ("implicit", "declared")):
        yield _build([_MATRIX[0]], ctor, assignment, group="declaration-only")
    for ctor, assign in (
        ("Chip(Chip const &other) : tip(other.tip) {}", "Chip &operator = (Chip other) { return *this; }"),
        ("Chip(Chip& ref, int scale = 1) {}", "Chip& operator=(Chip& ref) { return *this; }"),
    ):
        yield _build([_MATRIX[0]], "handwritten", "handwritten", spells=(ctor, assign), group="signatures")
    yield _build([_MATRIX[1]], "deleted", "deleted", group="signatures",
                 spells=("Chip(Chip const volatile &) = delete;", "Chip &operator=(volatile Chip &) = delete;"))
    yield _build([_MATRIX[0]], moves=(("move-constructor", "Chip(Chip&&) noexcept;"),), group="signatures")


def _controls():
    prefix = "struct Base { virtual ~Base() = default; };\n"
    for body in ("", "~Chip() = default;", "~Chip() override = default;"):
        yield prefix, "struct Chip : Base { int *tip; " + body + " }", "base"
    yield "template<class Hue> ", "struct Chip { Hue *tip; }", "template"
    yield "using Pen = int*;\n", "struct Chip { Pen tip; }", "alias"
    yield "#define TONE int\n", "struct Chip { TONE *tip; }", "macro"
    yield "struct Tint {};\n", "struct Chip { Tint shade; }", "class-subobject"
    for text, kind in (
        ("int *marks[3];", "array"),
        ("int (*paint)(int);", "function-pointer"),
        ("using Self = Chip; Chip(const Self&);", "alias"),
        ("template<class T> Chip(T);", "template"),
        ("Chip(Chip&); Chip(const Chip&);", "overload"),
        ("Chip& operator=(Chip&); Chip& operator=(const Chip&);", "overload"),
        ("struct Tiny { int *tip; };", "nested"),
        ("int (*tip);", "parenthesized"),
        ("".join(f"int point{i};" for i in range(129)), "budget"),
    ):
        yield "", "struct Chip { " + text + " }", kind
    yield "", "union Chip { int *tip; int weight; }", "union"
    yield " " * 65536, "struct Chip { int *tip; }", "budget"


def freeze():
    pairs = []
    move_sets = ((), _MOVES[:1], _MOVES[1:], _MOVES)
    for index, (field, c, a, m) in enumerate(product(_MATRIX, _FORMS, _FORMS, move_sets)):
        pairs.append(_build([field], c, a, m, header="class" if index % 3 == 1 else "struct",
                            select_name=index % 5 < 2))
    pairs.extend(_additional())
    for before, record, boundary in _controls():
        site = _site(before, record)
        empty = _member("unknown", None, [], [])
        pairs.append((dict(source=before + record + ";\n", **site),
                      dict(group="unsupported", boundary=boundary, complete=False, **site,
                           record=None, pointers=[], copyConstructor=empty, copyAssignment=empty, assumptions=[])))
    _require(len(pairs) == len({digest(x) for x, _ in pairs}), "duplicate source and query")
    inputs, labels = [], []
    for index, (query, label) in enumerate(sorted(pairs, key=lambda p: digest(p[0])), 1):
        inputs.append(dict(id=index, **query))
        labels.append(dict(id=index, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), rows=len(inputs),
                groups=Counter(y["group"] for y in labels), complete=sum(y["complete"] for y in labels),
                pointers=sum(len(y["pointers"]) for y in labels),
                statuses={k: Counter(y[k]["status"] for y in labels) for k in ("copyConstructor", "copyAssignment")})


def engine_digest():
    root = Path(__file__).resolve().parents[2] / "jstring"
    h = sha256()
    for p in sorted(root.rglob("*.py")):
        h.update(encode([p.relative_to(root).as_posix(), sha256(p.read_text(encoding="utf-8").encode()).hexdigest()]))
    return h.hexdigest()


def _query(row, baseline):
    from jstring import Inspector

    file, span = row["file"], row["byteOffset"]
    inspector = Inspector({file: row["source"]})
    ev = inspector.evaluator
    start, end = span["start"], span["end"]
    node = ev.exact_node(file, start, end)
    if node is None:
        return {"missing": "no-exact-node" if ev.root_of(file) else "parse-gap"}
    if baseline:
        old = inspector.at(file, start, end, facts=("syntax", "symbols", "types"))["facts"]
        return dict(complete={k: v.get("complete") for k, v in old.items()}, node=old["syntax"].get("kind"),
                    copyFields=any("copyConstructor" in v and "copyAssignment" in v for v in old.values()))

    from jstring.copy_members import describe
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    flow = DataFlow(ev, TypedCalls(ev, unit_for=inspector._unit), inspector._unit)
    unit = inspector._unit(enclosing(node), "cpp")
    begin = perf_counter_ns()
    fact = describe(flow, file, node, unit)
    return dict(elapsed=perf_counter_ns() - begin, fact=json.loads(encode(fact)))


def predict(inputs, baseline):
    _require(digest(inputs) == INPUTS, "input drift")
    engine = engine_digest()
    _require(not baseline or engine == BASE, "baseline drift")
    rows, times = [], []
    begin = perf_counter_ns()
    for entry in inputs:
        try:
            result = _query(entry, baseline)
        except Exception as exc:
            result = {"error": type(exc).__name__}
        if "elapsed" in result:
            times.append(result.pop("elapsed"))
        rows.append(dict(id=entry["id"], **result))
    timing = dict(wallNs=perf_counter_ns() - begin, directNs=sum(times), directCalls=len(times))
    return dict(inputs=INPUTS, baseline=baseline, engine=engine, rows=rows), timing


def _check(label, fact):
    if fact["kind"] != "copy-members":
        return "schema"
    if fact["complete"] is not label["complete"]:
        return "overclaim" if fact["complete"] else "unresolved"
    reasons = fact["reasons"]
    if not isinstance(reasons, list) or not all(isinstance(s, str) and s for s in reasons):
        return "schema"
    if bool(reasons) == label["complete"] or fact["assumptions"] != label["assumptions"]:
        return "scope"
    for key in ("line", "byteOffset", "record", "pointers", "copyConstructor", "copyAssignment"):
        if encode(label[key]) != encode(fact[key]):
            return "wrong-" + key
    return "correct"


def _spelling_only(label):
    # Deliberately supply exact declaration forms. Test the separate effect
    # of deletion rules without attributing this projection to an old engine.
    if not label["complete"]:
        return "outside"
    for key in ("copyConstructor", "copyAssignment"):
        expected = label[key]
        status = "defaulted" if expected["form"] == "implicit" else expected["form"]
        if status != expected["status"]:
            return "missed-deletion"
    return "correct"


def score(labels, predictions):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS, "registration mismatch")
    rows = predictions["rows"]
    _require([r["id"] for r in rows] == [y["id"] for y in labels], "row mismatch")
    outcomes, groups, misses = Counter(), Counter(), []
    for label, row in zip(labels, rows):
        if "error" in row or "missing" in row:
            outcome = row.get("missing", "exception")
        elif predictions["baseline"]:
            outcome = "copy-fields" if row["copyFields"] else "anchor-only"
        else:
            try:
                outcome = _check(label, row["fact"])
            except (KeyError, ValueError, TypeError):
                outcome = "schema"
        outcomes[outcome] += 1
        groups[label["group"] + "/" + outcome] += 1
        if outcome not in {"correct", "anchor-only", "copy-fields"}:
            misses.append([label["id"], outcome])
    return dict(outcomes=outcomes, groups=groups, misses=misses,
                spellingOnly=Counter(_spelling_only(y) for y in labels))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(required=True, dest="stage")
    for stage, files in (("freeze", ("inputs", "labels")), ("predict", ("inputs", "responses")),
                         ("score", ("labels", "responses", "out"))):
        command = stages.add_parser(stage)
        for f in files:
            command.add_argument("--" + f, type=Path, required=True)
        if stage == "predict":
            command.add_argument("--baseline", action="store_true")
    args = parser.parse_args()

    def save(path, obj):
        with path.open("xb") as fh:
            fh.write(encode(obj))

    if args.stage == "freeze":
        inputs, labels = freeze()
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "generator drift")
        save(args.inputs, inputs)
        save(args.labels, labels)
        result = summary(inputs, labels)
    elif args.stage == "predict":
        predictions, timing = predict(json.loads(args.inputs.read_bytes()), args.baseline)
        save(args.responses, predictions)
        result = dict(engine=predictions["engine"], responses=digest(predictions), **timing)
    else:
        scored = score(json.loads(args.labels.read_bytes()), json.loads(args.responses.read_bytes()))
        save(args.out, scored)
        result = dict(outcomes=scored["outcomes"], spellingOnly=scored["spellingOnly"])
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
