"""A bounded finite heap for a blind truth panel. Source is only a rendering."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import product
from typing import NamedTuple

from . import truth_oracle as prior


INPUTS = "a4a8c7e7fc317f37e0b13faa173c95b22429423f178ba13c9bcb84d5657738dc"
LABELS = "066b300eb5854c64811d937d069cf257a538b4b4689f6b8a21480d2f8703fe45"
BITS = ("pinned", "dark", "wide")
WORLDS = tuple(product((False, True), repeat=3))
MAX_COMMANDS, MAX_OBJECTS, MAX_PATH, MAX_SOURCE = 64, 32, 12, 4096


class Put(NamedTuple):
    target: str
    value: bool | str | dict


class Drop(NamedTuple):
    target: str


class Branch(NamedTuple):
    test: str
    yes: tuple
    no: tuple = ()


class Scene(NamedTuple):
    name: str
    commands: tuple
    probes: tuple
    scale: int = 0


@dataclass(frozen=True)
class Ref:
    index: int


class Abrupt(Exception):
    """Only a specified language exception. Model errors must stop the freeze."""


def _show(value):
    return f"obj{value.index}" if isinstance(value, Ref) else value


def _parts(path):
    keys = path.split(".")
    if len(keys) > MAX_PATH or any(not k.isascii() or not k.isidentifier() for k in keys):
        raise ValueError("invalid or oversized local path")
    return keys


class Heap:
    """A store for one concrete Boolean world. None represents JS undefined."""

    def __init__(self, bits):
        self.locals = dict(zip(BITS, bits, strict=True))
        self.objects = []
        self.events = []
        self.steps = 0

    def _fields(self, ref):
        if ref is None:
            raise Abrupt("missing-base")
        if not isinstance(ref, Ref):
            raise ValueError("expected local reference")
        return self.objects[ref.index]

    def read(self, path, py=True):
        if type(path) is bool:
            return path
        root, *keys = _parts(path)
        value = self.locals[root]
        self.events.append(["read", "local", root, _show(value)])
        for key in keys:
            fields = self._fields(value)
            self.events.append(["read", _show(value), key, _show(fields.get(key, "absent"))])
            if key not in fields and py:
                raise Abrupt("missing-key")
            value = fields.get(key)
        return value

    def _value(self, source):
        if not isinstance(source, dict):
            return self.read(source)
        if len(self.objects) >= MAX_OBJECTS:
            raise ValueError("object budget")
        fields = {k: self.read(v) for k, v in source.items()}
        ref = Ref(len(self.objects))
        self.objects.append(fields)
        self.events.append(["new", _show(ref), {k: _show(v) for k, v in fields.items()}])
        return ref

    def run(self, commands):
        for command in commands:
            self.steps += 1
            if self.steps > MAX_COMMANDS:
                raise ValueError("transition budget")
            if isinstance(command, Branch):
                guard = self.read(command.test)
                if type(guard) is not bool:
                    raise ValueError("expected normalized guard")
                self.events.append(["branch", command.test, guard])
                self.run(command.yes if guard else command.no)
                continue
            base, _, key = command.target.rpartition(".")
            if base:
                ref = self.read(base)
                target, owner = self._fields(ref), _show(ref)
            else:
                target, owner = self.locals, "local"
            if isinstance(command, Drop):
                if not base or key not in target:
                    raise ValueError("deletion must succeed in the prefix")
                del target[key]
                self.events.append(["delete", owner, key])
            elif isinstance(command, Put):
                target[key] = value = self._value(command.value)
                self.events.append(["write", owner, key, _show(value)])
            else:
                raise ValueError("unknown transition")

    def snapshot(self):
        def rendered(fields):
            return {k: _show(v) for k, v in fields.items()}

        return dict(locals=rendered(self.locals), objects=[rendered(row) for row in self.objects])

    def _truth(self, value, py):
        if isinstance(value, Ref):
            return bool(self._fields(value)) if py else True
        if value is None or type(value) is bool:
            return value is True
        raise ValueError("not a finite heap value")

    def test(self, expr, py):
        if not isinstance(expr, tuple):
            return self._truth(self.read(expr, py), py)
        op, *args = expr
        if op == "has":
            parent, _, key = args[0].rpartition(".")
            ref = self.read(parent, py)
            found = key in self._fields(ref)
            self.events.append(["has", _show(ref), key, found])
            return found
        if op in {"alias", "equal"}:
            a, b = (self.read(path, py) for path in args)
            if op == "alias" and not (isinstance(a, Ref) and isinstance(b, Ref)):
                raise ValueError("identity only applies to references")
            if op == "equal" and any(isinstance(x, Ref) for x in (a, b)):
                raise ValueError("do not compare container contents")
            return a == b
        first = self.test(args[0], py)
        if op == "and":
            return first and self.test(args[1], py)
        if op == "or":
            return first or self.test(args[1], py)
        if op == "select":
            return self.test(args[1 if first else 2], py)
        raise ValueError("unknown observation")

    def observe(self, expr, py):
        self.events = []
        error = None
        try:
            result = "T" if self.test(expr, py) else "F"
        except Abrupt as exc:
            result, error = "!", str(exc)
        return dict(result=result, error=error, reads=self.events)


def scenes():
    # Each group supplies a transition sequence and selected observables, never
    # a label. Names in strings denote slots or paths, not fragments to execute.
    initial = (Put("entry", dict(visible="pinned")), Put("link", "entry"))
    saved = initial + (Put("photo", "entry.visible"),)
    nested = initial + (Put("panel", dict(item="entry")), Put("copy", "panel"))
    yield Scene("live-and-saved", saved + (Put("link.visible", False),), (
        "entry.visible", "photo", ("equal", "entry.visible", "photo"), ("alias", "entry", "link")))
    yield Scene("store-twice", saved + (Put("entry.visible", "wide"), Put("link.visible", True)), (
        "entry.visible", ("equal", "entry.visible", "link.visible"), "photo", ("has", "link.visible")))
    yield Scene("rebind-root", saved + (Put("entry", dict(visible="wide")), Put("link.visible", False)), (
        ("alias", "entry", "link"), "entry.visible", "link.visible", ("equal", "entry.visible", "wide")))
    yield Scene("independent-copies", initial + (
        Put("other", dict(visible="entry.visible")), Put("entry.visible", True)), (
        ("alias", "other", "link"), ("equal", "other.visible", "pinned"),
        ("equal", "other.visible", "entry.visible"), "link.visible"))
    yield Scene("conditional-detach", saved + (
        Branch("wide", (Put("link", dict(visible="dark")),)), Put("link.visible", False)), (
        ("alias", "link", "entry"), ("and", "wide", "entry.visible"),
        ("select", "wide", ("equal", "entry.visible", "photo"), True), "link.visible"))
    yield Scene("three-objects", (
        Put("front", dict(visible=False)), Put("back", dict(visible=False)), Put("fold", dict(visible=False)),
        Put("current", "front"),
        Branch("pinned", (Put("current", "back"),), (Branch("dark", (Put("current", "fold"),)),)),
        Put("current.visible", True)), (
        "current.visible", ("or", "front.visible", ("or", "fold.visible", "back.visible")),
        ("and", "back.visible", "fold.visible"), ("alias", "current", "front")))
    yield Scene("field-branch", initial + (
        Put("entry.compact", "wide"),
        Branch("link.compact", (Put("entry.visible", True),), (Put("link.visible", False),))), (
        ("equal", "entry.visible", "wide"), "link.visible",
        ("select", "entry.compact", "entry.visible", True), ("and", "wide", ("equal", "link.visible", False))))
    yield Scene("new-child", nested + (
        Put("copy.item", dict(visible="dark")), Put("link.visible", True)), (
        ("alias", "panel.item", "link"), "entry.visible", ("equal", "panel.item.visible", "dark"),
        ("equal", "panel.item.visible", "entry.visible")))
    yield Scene("retained-child", nested + (
        Put("leaf", "panel.item"), Put("panel", {}), Put("leaf.visible", False)), (
        "copy.item.visible", ("alias", "copy.item", "entry"),
        ("has", "panel.item"), "panel.item.visible"))
    yield Scene("conditional-child", nested + (
        Branch("wide", (Put("panel.item", {}),)), Put("link.visible", True)), (
        "copy.item.visible", ("has", "copy.item.visible"), ("and", ("has", "panel.item.visible"), "panel.item.visible"),
        ("or", "wide", "copy.item.visible")))
    yield Scene("remove-only-key", saved + (Drop("link.visible"),), (
        "entry", "entry.visible", ("has", "link.visible"), ("equal", "photo", "entry.visible")))
    yield Scene("conditional-remove", saved + (Branch("pinned", (Drop("link.visible"),)),), (
        "entry.visible", ("select", "pinned", False, "entry.visible"),
        ("and", ("has", "entry.visible"), "link.visible"), ("equal", "photo", "link.visible")))
    yield Scene("repair", saved + (Drop("entry.visible"), Put("link.visible", "photo")), (
        ("has", "entry.visible"), ("equal", "link.visible", "pinned"), "entry.visible", ("alias", "entry", "link")))
    yield Scene("drop-parent", nested + (Drop("copy.item"),), (
        "panel.item.visible", ("has", "copy.item.visible"),
        ("and", ("has", "panel.item"), "panel.item.visible"), "link.visible"))
    yield Scene("conditional-parent", nested + (
        Put("link.visible", True), Branch("dark", (Drop("copy.item"),))), (
        "panel.item.visible", ("equal", "panel.item.visible", False),
        ("select", "dark", True, "panel.item.visible"), ("select", "dark", "panel.item.visible", False)))
    yield Scene("partial-repair", nested + (
        Drop("panel.item"), Branch("pinned", (Put("copy.item", dict(visible=False)),))), (
        "panel.item.visible", ("has", "copy.item.visible"),
        ("select", "pinned", False, "copy.item.visible"), ("or", ("has", "panel.item"), "copy.item.visible")))
    yield Scene("chosen-parent", (
        Put("tile", dict(visible=True)), Put("left", dict(item="tile")), Put("right", dict(item="tile")),
        Branch("dark", (Put("focus", "left"),), (Put("focus", "right"),)), Drop("focus.item")), (
        "left.item.visible", "right.item.visible", ("and", "left.item.visible", "right.item.visible"),
        ("select", "dark", "left.item.visible", "right.item.visible")))
    yield Scene("restored-parent", nested + (
        Drop("copy.item"), Put("panel.item", "entry"), Put("copy.item.visible", "wide")), (
        ("alias", "panel.item", "entry"), ("equal", "entry.visible", "wide"),
        ("equal", "link.visible", "copy.item.visible"), "panel.item.visible"))
    yield Scene("double-rebind", nested + (
        Put("panel", dict(item="entry")), Put("link", dict(visible=True)), Put("panel.item", "link"),
        Put("copy.item.visible", False)), (
        ("alias", "panel.item", "copy.item"), "entry.visible", "panel.item.visible", "copy.item.visible"))
    yield Scene("invalidate-branch", nested + (
        Put("link.visible", False), Branch("pinned", (Put("copy", {}),), (Put("panel", {}),))), (
        "panel.item.visible", "copy.item.visible", ("or", "panel.item.visible", "copy.item.visible"),
        ("select", "pinned", "panel.item.visible", "copy.item.visible")))

    # Vary one syntactic dimension at a time. No target loop is generated.
    for n in (3, 11, 27):
        commands = tuple(Put("link.visible", ("wide", "dark")[i % 2]) for i in range(n))
        yield Scene("writes", initial + commands, (
            ("equal", "entry.visible", "wide"), ("equal", "link.visible", "entry.visible"), "entry.visible"), n)
    for n in (1, 5, 12):
        commands = tuple(Branch(BITS[i % 3], (Put("entry.visible", True),), (Put("link.visible", False),))
                         for i in range(n))
        yield Scene("branches", initial + commands, (
            ("equal", "entry.visible", BITS[(n - 1) % 3]), "entry.visible", ("has", "link.visible")), n)
    for n in (2, 5, 9):
        commands = (Put("top", "entry"),) + tuple(Put("top", dict(item="top")) for _ in range(n))
        path = "top" + ".item" * n
        yield Scene("depth", initial + commands + (Put("link.visible", False),), (
            ("alias", path, "entry"), path + ".visible", ("has", path + ".visible")), n)


def _expr(value, py):
    if type(value) is bool:
        return str(value) if py else str(value).lower()
    if isinstance(value, str):
        root, *keys = _parts(value)
        return root + "".join(f"['{k}']" for k in keys)
    if isinstance(value, dict):
        return "{" + ", ".join(f"'{k}': {_expr(v, py)}" for k, v in value.items()) + "}"
    op, *args = value
    if op == "has":
        parent, _, key = args[0].rpartition(".")
        return f"'{key}' in {_expr(parent, py)}"
    a, b, *rest = [_expr(arg, py) for arg in args]
    if op == "select":
        return f"({b}) if ({a}) else ({rest[0]})" if py else f"({a}) ? ({b}) : ({rest[0]})"
    operators = {"alias": "is", "equal": "==", "and": "and", "or": "or"} if py else {
        "alias": "===", "equal": "===", "and": "&&", "or": "||"}
    return f"({a}) {operators[op]} ({b})"


def _body(commands, py, names, depth=1):
    lines = []
    pad = "    " * depth
    for command in commands:
        if isinstance(command, Branch):
            test = _expr(command.test, py)
            lines.append(pad + (f"if {test}:" if py else f"if ({test}) {{"))
            lines.extend(_body(command.yes, py, names, depth + 1))
            if command.no:
                lines.append(pad + ("else:" if py else "} else {"))
                lines.extend(_body(command.no, py, names, depth + 1))
            if not py:
                lines.append(pad + "}")
        else:
            target = _expr(command.target, py)
            if isinstance(command, Put):
                if "." not in command.target:
                    names.add(command.target)
                text = target + " = " + _expr(command.value, py)
            else:
                text = ("del " if py else "delete ") + target
            lines.append(pad + text + ("" if py else ";"))
    return lines


def render(scene, probe, py):
    names = set()
    body = _body(scene.commands, py, names)
    language = "python" if py else "javascript"
    prefix = "def display(a, b, c):\n" if py else "function display(a, b, c) {\n"
    for name, raw in zip(BITS, "abc", strict=True):
        prefix += f"    {name} = not not {raw}\n" if py else f"    const {name} = !!{raw};\n"
    if not py:
        prefix += "    let " + ", ".join(sorted(names)) + ";\n"
    prefix += "\n".join(body) + ("\n    view = " if py else "\n    const view = ")
    text = _expr(probe, py)
    source = prefix + text + ("\n" if py else ";\n}\n")
    start = len(prefix.encode())
    end = start + len(text.encode())
    if len(source.encode()) > MAX_SOURCE:
        raise ValueError("source budget")
    tree = prior._parser(language).parse(source.encode()).root_node
    node = tree.named_descendant_for_byte_range(start, end)
    if (tree.has_error or not node or node.byte_range != (start, end) or node.text != text.encode()
            or not node.parent or node.parent.child_by_field_name("right" if py else "value") != node):
        raise ValueError("expression is not the requested node")
    query = dict(file=prior.FILES[language], language=language, source=source,
                 span=[start, end], line=node.start_point.row + 1)
    return dict(id=prior._digest(query), **query)


def classify(table):
    if len(table) != len(WORLDS) or set(table) - set("TF!"):
        raise ValueError("invalid heap truth table")
    normal = set(table) - {"!"}
    if len(normal) != 1:
        return ("mixed" if normal else "abrupt"), "unknown"
    return ("normal" if "!" in table else "closed",
            "always-true" if "T" in normal else "always-false")


def corpus():
    states, inputs, rows, seen = {}, [], [], set()
    for scene in scenes():
        name = scene.name + (f"-{scene.scale}" if scene.scale else "")
        if name in states:
            raise ValueError("duplicate scene")
        states[name], heaps = [], []
        for bits in WORLDS:
            heap = Heap(bits)
            heap.run(scene.commands)  # Strict reads; invalid prefixes never become test labels.
            states[name].append(dict(bits=list(bits), events=heap.events, final=heap.snapshot()))
            heaps.append(heap)
        for index, probe in enumerate(scene.probes):
            for py in (True, False):
                query = render(scene, probe, py)
                if query["id"] in seen:
                    raise ValueError("duplicate position")
                seen.add(query["id"])
                observations = [heap.observe(probe, py) for heap in heaps]
                table = "".join(o["result"] for o in observations)
                group, verdict = classify(table)
                rows.append(dict(id=query["id"], scene=name, family=scene.name, scale=scene.scale,
                                 index=index, table=table, group=group, verdict=verdict,
                                 observations=observations))
                inputs.append(query)
        if any(heap.snapshot() != state["final"] for heap, state in zip(heaps, states[name], strict=True)):
            raise ValueError("impure observation")
    return inputs, dict(states=states, rows=rows)


def predict(inputs, inspector_class):
    if prior._digest(inputs) != INPUTS:
        raise ValueError("unexpected queries")
    rows = []
    for item in inputs:
        file = item["file"]
        try:
            answer = inspector_class({file: item["source"]}).at(file, *item["span"], facts="truth")
            prior.encode(answer)
        except Exception as exc:
            answer = dict(exception=type(exc).__name__)
        rows.append(dict(id=item["id"], answer=answer))
    return dict(inputs=INPUTS, rows=rows)


def score(inputs, labels, run):
    if (prior._digest(inputs), prior._digest(labels), run.get("inputs")) != (INPUTS, LABELS, INPUTS):
        raise ValueError("digest mismatch")
    groups, languages, families, scales = (defaultdict(Counter) for _ in range(4))
    pairs = defaultdict(dict)
    rows = []
    for item, expected, record in zip(inputs, labels["rows"], run["rows"], strict=True):
        if item["id"] != expected["id"] or item["id"] != record.get("id"):
            raise ValueError("changed query order")
        status = prior.project(item, expected, record.get("answer"))
        language = item["language"]
        group = expected["group"]
        scene = expected["scene"]
        groups[group][status] += 1
        languages[language + "/" + group][status] += 1
        families[expected["family"] + "/" + group][status] += 1
        if expected["scale"]:
            scales[scene + "/" + language + "/" + group][status] += 1
        pairs[scene + "/" + str(expected["index"])][language] = status
        rows.append(dict(id=item["id"], group=group, verdict=expected["verdict"], status=status))
    return dict(groups=groups, languages=languages, families=families, scales=scales,
                pairs=pairs, details=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "predict", "score"):
        command = modes.add_parser(name)
        command.add_argument("--inputs", required=True)
        if name != "predict":
            command.add_argument("--labels", required=True)
        if name != "freeze":
            command.add_argument("--predictions", required=True)
        if name == "score":
            command.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.action == "freeze":
        inputs, labels = corpus()
        if (prior._digest(inputs), prior._digest(labels)) != (INPUTS, LABELS):
            raise ValueError("panel changed")
        prior._write(args.inputs, inputs)
        prior._write(args.labels, labels)
        print(prior.encode(prior.totals(inputs, labels["rows"])).decode().strip())
    elif args.action == "predict":
        inputs = prior._load(args.inputs, INPUTS)
        from jstring import Inspector
        prior._write(args.predictions, predict(inputs, Inspector))
    else:
        report = score(prior._load(args.inputs, INPUTS), prior._load(args.labels, LABELS),
                       prior._load(args.predictions))
        prior._write(args.out, report)
        print(prior.encode(report["groups"]).decode().strip())


if __name__ == "__main__":
    main()
