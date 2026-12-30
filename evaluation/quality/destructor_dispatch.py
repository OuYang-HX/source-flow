"""Preregistered C++ declaration cases, with no builds or source execution."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


_INPUTS = "c98e0923b778635bf546cfb30a97934bbbb24c5cef30419cc9adab03a4fbcc6e"
_LABELS = "0c99cbd7cd5cc8354e672e0dc5abca77420ed163f7e33a798efc73df54600620"
_FILE = "Drawing.cpp"
_PREFIX = "// 几何\n"


@dataclass(frozen=True)
class Layer:
    name: str
    form: str = "implicit"
    virtual: bool = False
    markers: str = ""
    kind: str = "struct"
    access: str = ""
    inheritance: str = ""
    closed: bool = False
    fields: str = ""
    params: str = ""
    spec: str = ""
    inline: bool = False

    def render(self, base):
        head = self.kind + " " + self.name + (" final" if self.closed else "")
        if base:
            head += " : " + (self.inheritance + " " if self.inheritance else "") + base
        start = head + " { "
        if self.fields:
            start += self.fields + " "
        if self.access:
            start += self.access + ": "
        method = ""
        if self.form != "implicit":
            prefix = ("inline " if self.inline else "") + ("virtual " if self.virtual else "")
            suffix = "".join(" " + s for s in (self.spec, self.markers) if s)
            ending = {"declared": ";", "defaulted": " = default;", "body": " {}"}[self.form]
            method = prefix + "~" + self.name + "(" + self.params + ")" + suffix + ending
        return head, start, method


def _loc(line, start, size):
    return dict(file=_FILE, line=line, byteOffset=dict(start=start, end=start + size))


def _example(tag, layers, *, name_only=False, extra=""):
    # Only declared parent layers participate. 'extra' contains unrelated
    # geometry, useful for proving that virtuality stays on a single chain.
    source, rows = _PREFIX + extra, []
    for i, item in enumerate(layers):
        base = layers[i - 1].name if i else ""
        head, prefix, method = item.render(base)
        record = prefix + method + " }"
        line, offset = source.count("\n") + 1, len(source.encode())
        decl = _loc(line, offset + len(item.kind) + 1, len(item.name))
        access = "public" if item.form == "implicit" else (
            item.access or ("public" if item.kind == "struct" else "private"))
        # Independent oracle from the set of earlier explicitly marked layers.
        previous = any(level.virtual for level in layers[:i])
        target = dict(form=item.form, access=access, writtenVirtual=item.virtual,
                      writtenOverride="override" in item.markers.split(), writtenFinal="final" in item.markers.split(),
                      classFinal=item.closed, overrides=previous,
                      status="virtual" if any(level.virtual for level in layers[:i + 1]) else "nonvirtual")
        rows.append(dict(target, declaration=decl,
                         base=_loc(line, offset + len(head) - len(base), len(base)) if base else None,
                         destructor=_loc(line, offset + len(prefix), len(method)) if method else None))
        source += record + ";\n"
    site = decl if name_only else _loc(line, offset, len(record))
    query = dict(id=tag, source=source, site=site)
    return query, dict(target, chain=rows)


def _controlled(tag, declaration, prefix="", *, name="Leaf"):
    head = _PREFIX + prefix
    marker = name if name else declaration
    start = len(head.encode()) + declaration.index(marker)
    site = _loc(head.count("\n") + 1, start, len(marker))
    query = dict(id="guard-" + tag, source=head + declaration + ";\n", site=site)
    return query, dict(status="unknown", chain=[])


def _cases():
    shapes = [("implicit", False)] + list(product(("declared", "defaulted", "body"), (False, True)))
    for i, (form, virt) in enumerate(shapes):
        for kind in ("class", "struct"):
            yield _example(f"root-{kind}-{i}", [Layer("Origin", form, virt, kind=kind)], name_only=kind == "class")
        base = Layer("Shape", form, virt, kind="class" if i % 2 else "struct",
                     access="protected" if i % 2 else "public", fields="int width;")
        styles = [(False, ""), (True, ""), (True, "final")]
        if virt:
            styles += [(False, "override"), (False, "final"), (False, "override final"), (True, "override")]
        variants = [("implicit", (False, ""))] + list(product(("declared", "defaulted", "body"), styles))
        for j, (written, (keyword, markers)) in enumerate(variants):
            child = Layer("Segment", written, keyword, markers, kind="class" if j % 2 else "struct",
                          access=("", "public", "private", "protected")[j % 4],
                          inheritance=("", "private", "protected", "public")[(i + j) % 4],
                          closed=(i + j) % 3 == 0)
            yield _example(f"edge-{i}-{j}", [base, child], name_only=(i + j) % 2 == 0)

    for depth in (3, 5, 16):
        for lead in (-1, 0, 1, depth - 1):
            layers = [Layer(f"Plane{i}", "defaulted" if i == lead else "implicit", i == lead)
                      for i in range(depth)]
            yield _example(f"depth-{depth}-{lead}", layers, name_only=lead == 0)
    yield _example("sibling", [Layer("Circle"), Layer("Ring", "declared")],
                   extra="struct Polygon { virtual ~Polygon() {} };\n")
    yield _example("other-method", [Layer("Path", fields="virtual void trace() const;"), Layer("Arc")])
    yield _example("virtual-word", [Layer("Point", fields="/* virtual ~Point() */ int y;"),
                                    Layer("Corner", "defaulted", fields="virtual void show() {}")])
    yield _example("without-args", [Layer("Curve", "body", True, params="void", spec="noexcept", inline=True),
                                    Layer("Wave", "declared", markers="final override", spec="noexcept(true)")])
    yield _example("mixed", [Layer("Grid", "declared", True), Layer("Frame", "body", markers="override"),
                             Layer("Border", kind="class", access="private"),
                             Layer("Inset", "defaulted", markers="override", closed=True)])

    virtual = "struct Shape { virtual ~Shape() = default; };\n"
    plain = "struct Shape {};\n"
    yield _controlled("override-alone", "struct Leaf { ~Leaf() override; }")
    yield _controlled("keyword-override", "struct Leaf : Shape { virtual ~Leaf() override; }", plain)
    yield _controlled("final-alone", "struct Leaf { ~Leaf() final; }")
    yield _controlled("class-final", "struct Leaf : Shape {}", "struct Shape final {};\n")
    yield _controlled("final-implicit", "struct Leaf : Shape {}", "struct Shape { virtual ~Shape() final; };\n")
    yield _controlled("final-declared", "struct Leaf : Shape { ~Leaf() override {} }",
                      "struct Shape { virtual ~Shape() final {} };\n")
    yield _controlled("private-parent", "struct Leaf : Shape {}", "class Shape { virtual ~Shape() {} };\n")
    yield _controlled("deleted", "struct Leaf { ~Leaf() = delete; }")
    yield _controlled("abstract", "struct Leaf { virtual ~Leaf() = 0; }")
    yield _controlled("wrong-owner", "struct Leaf { ~Shape(); }", plain)
    yield _controlled("argument", "struct Leaf { ~Leaf(int level); }")
    yield _controlled("variadic", "struct Leaf { ~Leaf(...); }")
    yield _controlled("qualifier", "struct Leaf { ~Leaf() const; }")
    yield _controlled("exception", "struct Leaf : Shape { ~Leaf() noexcept(false); }", virtual)
    yield _controlled("duplicate", "struct Leaf { ~Leaf(); ~Leaf() {} }")
    yield _controlled("duplicate-class", "struct Leaf {}", "struct Leaf {};\n")
    yield _controlled("duplicate-marker", "struct Leaf : Shape { ~Leaf() override override; }", virtual)
    yield _controlled("foreign", "struct Leaf : Shape {}")
    yield _controlled("forward", "struct Leaf : Shape {}", "struct Shape;\n")
    yield _controlled("ambiguous", "struct Leaf : Shape {}", plain + virtual)
    yield _controlled("alias", "struct Leaf : Contour {}", virtual + "using Contour = Shape;\n")
    yield _controlled("multiple", "struct Leaf : Shape, Edge {}", virtual + "struct Edge {};\n")
    yield _controlled("virtual-base", "struct Leaf : virtual Shape {}", virtual)
    yield _controlled("templated", "struct Leaf : Mesh<int> {}", "template<class T> struct Mesh {};\n")
    yield _controlled("qualified", "struct Leaf : Art::Shape {}", "namespace Art { struct Shape {}; }\n")
    yield _controlled("macro", "struct Leaf : Shape {}", "#define Tone int\n" + virtual)
    yield _controlled("complex", "struct Leaf { ~Leaf() { int count = 0; } }")
    yield _controlled("subobject", "struct Leaf { Shape edge; }", virtual)
    yield _controlled("deep", "struct Leaf : Plane15 {}", "struct Plane0 {};\n" + "".join(
        f"struct Plane{i} : Plane{i - 1} {{}};\n" for i in range(1, 16)))
    yield _controlled("records", "struct Leaf {}", "".join(f"struct Row{i} {{}};\n" for i in range(32)))
    yield _controlled("members", "struct Leaf { " + " ".join(f"int angle{i};" for i in range(65)) + " }")
    yield _controlled("bytes", "struct Leaf {}", "/*" + "-" * 32768 + "*/\n")


def _encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def register():
    rows = list(_cases())
    inputs = [q for q, _ in rows]
    labels = {q["id"]: truth for q, truth in rows}
    if len(labels) != len(rows) or len({_digest((q["source"], q["site"])) for q in inputs}) != len(rows):
        raise ValueError("duplicate cases")
    hashes = [_digest(inputs), _digest(labels)]
    if hashes != [_INPUTS, _LABELS]:
        raise ValueError(f"registration changed {hashes}")
    exact = [l for l in labels.values() if l["chain"]]
    inventory = dict(inputs=_INPUTS, labels=_LABELS, queries=len(inputs),
                     statuses=dict(Counter(l["status"] for l in labels.values())),
                     forms=dict(Counter(l["form"] for l in exact)),
                     chains=sum(len(l["chain"]) for l in exact),
                     derived=sum(len(l["chain"]) > 1 for l in exact),
                     overrides=sum(l["overrides"] for l in exact),
                     unwritten=sum(l["overrides"] and not l["writtenVirtual"] for l in exact))
    return dict(inventory=inventory, queries=inputs, labels=labels)


def _read(view, site, mode):
    if mode == "old":
        return view.at(_FILE, **site, facts="syntax,symbols,types,copy_members")
    if mode == "public":
        return view.at(_FILE, **site, facts="destructor_dispatch")["facts"]["destructor_dispatch"]
    from jstring.destructor_dispatch import describe
    root = view.evaluator.root_of(_FILE)
    node = view.evaluator.exact_node(_FILE, **site)
    return describe(view._ensure_flow(), _FILE, node, view._unit(root, "cpp"))


def _baseline(answer, label, counts):
    facts = answer["facts"]
    counts["copyComplete"] += bool(facts["copy_members"]["complete"])
    counts["nativeAnswer"] += any("destructor" in row or "destructorDispatch" in row
                                  for row in facts.values() if isinstance(row, dict))
    if not label["chain"]:
        counts["outside"] += 1
        return
    if len(label["chain"]) > 1:
        counts["derivedCopyComplete"] += bool(facts["copy_members"]["complete"])
    # Optimistic spelling controls. Supply perfect selected-class markings
    # from the registration without giving either control the base chain.
    word = label["writtenVirtual"]
    marked = word or label["writtenOverride"] or label["writtenFinal"]
    for key, predicted in (("virtualWord", word), ("anyMarker", marked)):
        truth = label["status"] == "virtual"
        counts[key + ("Correct" if predicted == truth else "FalseVirtual" if predicted else "MissedVirtual")] += 1


def _score(answer, site, expected, counts):
    aligned = (answer.get("kind") == "destructor-dispatch" and answer.get("line") == site["line"]
               and answer.get("byteOffset") == site["byteOffset"])
    if not aligned:
        counts["unaligned"] += 1
    if expected["chain"]:
        ok = (aligned and answer.get("complete") is True and bool(answer.get("assumptions"))
              and answer.get("reasons") == [] and all(answer.get(k) == v for k, v in expected.items()))
        outcome = ("Exact" if ok else "Unknown" if answer.get("complete") is False else
                   "WrongDirection" if answer.get("status") != expected["status"] else "EvidenceError")
        counts[expected["status"] + outcome] += 1
    else:
        ok = (aligned and answer.get("complete") is False and answer.get("status") == "unknown"
              and bool(answer.get("reasons")) and answer.get("chain") == []
              and all(answer.get(key) is None for key in ("form", "access", "writtenVirtual", "writtenOverride",
                                                          "writtenFinal", "classFinal", "overrides")))
        counts["guardExact" if ok else "guardFailed"] += 1
    return ok


def replay(ledger, mode, reverse=False):
    from jstring.inspection import Inspector

    counts, cases = Counter(), {}
    for q in reversed(ledger["queries"]) if reverse else ledger["queries"]:
        view = Inspector({_FILE: q["source"]})
        site = q["site"]["byteOffset"]
        label = ledger["labels"][q["id"]]
        answer = _read(view, site, mode)
        if mode == "old":
            _baseline(answer, label, counts)
            ok = answer.get("byteOffset") == site
        else:
            ok = _score(answer, q["site"], label, counts)
        if _read(view, site, mode) != answer:
            counts["repeatChanged"] += 1
            ok = False
        cases[q["id"]] = dict(response=answer, ok=ok)
    return dict(inventory=ledger["inventory"], counts=dict(counts), digest=_digest(cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    ledger = register()
    result = ledger if args.mode == "freeze" else replay(ledger, args.mode, args.reverse)
    raw = _encode(result)
    with args.output.open("xb") as file:
        file.write(raw)
    print(json.dumps({k: v for k, v in result.items() if k in {"inventory", "counts", "digest"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != raw:
        raise SystemExit("full response differs")
    if any(not entry["ok"] for entry in result.get("cases", {}).values()):
        raise SystemExit("review recorded discrepancies")


if __name__ == "__main__":
    main()
