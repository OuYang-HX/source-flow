"""Independent evidence at closure creation, initialization and local reads."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from textwrap import indent
from typing import NamedTuple

from . import truth_oracle as prior


LANGUAGES = ("python", "javascript", "typescript")
INPUTS = "de91dfdb0b6f2cb349679a118f1baf4360e5d0754282690dd54c7043487c5f22"
LABELS = "d941d32f8150be0a66a8d06bdb89b3c170e6873978f0c3d1a3324c484c4ba106"


class Timeline(NamedTuple):
    name: str
    prepare: tuple[str, str]
    update: tuple[str, str]
    read: tuple[str, str]
    early: str  # Expression at Python definition, before later writes.
    late: str   # Expression in an escaped closure, after later writes.


# Each column describes one outer input (u,v), in 00, 01, 10, 11 order.
# Both tables are handwritten. The closure variants do not share an execution.
_ROW = ("pos = 0\nstrip = [False, False]", "let pos = 0; let strip = [false, false];")
_OBJECTS = ("first = {'on': False}\nnextOne = {'on': False}\nptr = first",
            "let first = {on: false}; let nextOne = {on: false}; let ptr = first;")
_DEEP = ("page['label']['on']", "page.label.on")
_INIT = ("page = {}", "let page = {};")
_FLAG = ("code = u", "let code = u;")
_FLIP = ("code = not code", "code = !code;")
_SAME = ("code == original", "code === original")
_COPY = ("code = u\noriginal = code", "let code = u; let original = code;")
_TIMES = (
    Timeline("enable", ("code = False", "let code = false;"), ("code = True", "code = true;"),
             ("code", "code"), "FFFF", "TTTT"),
    Timeline("disable", ("code = True", "let code = true;"), ("code = False", "code = false;"),
             ("code", "code"), "TTTT", "FFFF"),
    Timeline("save-value", _COPY, _FLIP, _SAME, "TTTT", "FFFF"),
    Timeline("conditional-flip", _COPY, ("if v:\n    code = not u", "if (v) { code = !u; }"),
             _SAME, "TTTT", "TFTF"),
    Timeline("parallel", ("x = True\ny = False", "let x = true; let y = false;"),
             ("x, y = y, x", "[x, y] = [y, x];"), ("y and not x", "y && !x"), "FFFF", "TTTT"),
    Timeline("index-first", _ROW, ("pos, strip[pos] = 1, True", "[pos, strip[pos]] = [1, true];"),
             ("strip[1]", "strip[1]"), "FFFF", "TTTT"),
    Timeline("index-last", _ROW, ("strip[pos], pos = True, 1", "[strip[pos], pos] = [true, 1];"),
             ("strip[1]", "strip[1]"), "FFFF", "FFFF"),
    Timeline("saved-index", ("pos = 0\nstrip = [u, v]", "let pos = 0; let strip = [u, v];"),
             ("pos, strip[pos] = 1, strip[pos]", "[pos, strip[pos]] = [1, strip[pos]];"),
             ("strip[1] == u", "strip[1] === u"), "TFFT", "TTTT"),
    Timeline("reference-first", _OBJECTS,
             ("ptr, ptr['on'] = nextOne, True", "[ptr, ptr.on] = [nextOne, true];"),
             ("first['on']", "first.on"), "FFFF", "FFFF"),
    Timeline("reference-last", _OBJECTS,
             ("ptr['on'], ptr = True, nextOne", "[ptr.on, ptr] = [true, nextOne];"),
             ("first['on']", "first.on"), "FFFF", "TTTT"),
    Timeline("duplicate-target", _FLAG, ("code, code = v, not u", "[code, code] = [v, !u];"),
             ("code == u", "code === u"), "TTTT", "FFFF"),
    Timeline("chain", ("x = False\ny = True", "let x = false; let y = true;"),
             ("y = x = u", "y = x = u;"), ("y == x", "y === x"), "FFFF", "TTTT"),
    Timeline("later-local", ("", ""), ("code = not u", "let code = !u;"),
             ("code", "code"), "!!!!", "TTFF"),
    Timeline("partial-local", ("if u:\n    code = False", "let code; if (u) { code = false; }"),
             ("code = True", "code = true;"), ("code", "code"), "!!FF", "TTTT"),
    Timeline("remove-child", ("page = {'label': {'on': True}}\nhand = page",
                              "let page = {label: {on: true}}; let hand = page;"),
             ("del hand['label']", "delete hand.label;"), _DEEP, "TTTT", "!!!!"),
    Timeline("supply-child", _INIT, ("page['label'] = {'on': False}", "page.label = {on: false};"),
             _DEEP, "!!!!", "FFFF"),
    Timeline("conditional-delete", ("page = {'label': {'on': False}}", "let page = {label: {on: false}};"),
             ("if u:\n    del page['label']", "if (u) { delete page.label; }"), _DEEP, "FFFF", "FF!!"),
    Timeline("conditional-repair",
             ("page = {}\nif v:\n    page['label'] = {'on': True}",
              "let page = {}; if (v) { page.label = {on: true}; }"),
             ("if u:\n    page['label'] = {'on': True}", "if (u) { page.label = {on: true}; }"),
             _DEEP, "!T!T", "!TTT"),
    Timeline("reverse-error", _FLAG, _FLIP,
             ("7 if code else {}['absent']", "code ? 7 : null.absent"), "!!TT", "TT!!"),
    Timeline("new-error", ("code = False", "let code = false;"), ("code = True", "code = true;"),
             ("{}['absent'] if code else 0", "code ? null.absent : 0"), "FFFF", "!!!!"),
    Timeline("protected-read", ("if u:\n    code = v", "let code; if (u) { code = v; }"),
             ("if u:\n    code = False", "if (u) { code = false; }"),
             ("code if u else False", "u ? code : false"), "FFFT", "FFFF"),
    Timeline("unrepaired-alias", ("page = {}\nhand = page", "let page = {}; let hand = page;"),
             ("page = {'label': {'on': True}}", "page = {label: {on: true}};"),
             ("hand['label']['on']", "hand.label.on"), "!!!!", "!!!!"),
    Timeline("either-write", ("x = u\ny = v", "let x = u; let y = v;"),
             ("if u:\n    y = x\nelse:\n    x = y", "if (u) { y = x; } else { x = y; }"),
             ("x != y", "x !== y"), "FTTF", "FFFF"),
    Timeline("partial-slot", ("page = {}\nif u:\n    page['label'] = {'on': False}",
                              "let page = {}; if (u) { page.label = {on: false}; }"),
             ("hand = page", "let hand = page;"), _DEEP, "!!FF", "!!FF"),
)


class Scope(NamedTuple):
    name: str
    stage: str
    py: str
    js: str
    python: str
    ecma: str


# 'selected' fixes only the demand for this initializer. 'earlier' and
# 'argument' describe omission, explicit false and explicit true in that order.
_SCOPES = (
    Scope("self", "selected",
          "tone = True\ndef render(tone=@tone@):\n    return tone",
          "let tone = true; function render(tone = @tone@) { return tone; }", "T", "!"),
    Scope("later", "selected",
          "tone = False\ndef render(mark=@tone@, tone=True):\n    return mark",
          "let tone = false; function render(mark = @tone@, tone = true) { return mark; }", "F", "!"),
    Scope("earlier", "earlier",
          "tone = False\ndef render(tone=True, mark=@tone@):\n    return mark",
          "let tone = false; function render(tone = true, mark = @tone@) { return mark; }", "FFF", "TFT"),
    Scope("earlier-negated", "earlier",
          "tone = True\ndef render(tone=False, mark=@not tone@):\n    return mark",
          "let tone = true; function render(tone = false, mark = @!tone@) { return mark; }", "FFF", "TTF"),
    Scope("body-scope", "selected",
          "tone = True\ndef render(mark=@tone@):\n    tone = True\n    return mark\ntone = False",
          "let tone = true; function render(mark = @tone@) { var tone = true; return mark; } tone = false;",
          "T", "F"),
    Scope("argument-overrides", "argument",
          "def render(tone=True):\n    return @tone@",
          "function render(tone = true) { return @tone@; }", "TFT", "TFT"),
    Scope("argument-negated", "argument",
          "def render(tone=False):\n    return @not tone@",
          "function render(tone = false) { return @!tone@; }", "TTF", "TTF"),
    Scope("body-binding", "argument",
          "tone = True\ndef render(flag=False):\n    tone = not flag\n    return @tone@",
          "let tone = true; function render(flag = false) { let tone = !flag; return @tone@; }",
          "TTF", "TTF"),
    Scope("exception-when-true", "argument",
          "def render(flag=True):\n    return @{}['ink'] if flag else 0@",
          "function render(flag = true) { return @flag ? null.ink : 0@; }", "!F!", "!F!"),
    Scope("exception-when-false", "argument",
          "def render(flag=False):\n    return @8 if flag else {}['ink']@",
          "function render(flag = false) { return @flag ? 8 : null.ink@; }", "!!T", "!!T"),
    Scope("either-argument", "argument",
          "def render(flag=False):\n    return @8 if flag else 1@",
          "function render(flag = false) { return @flag ? 8 : 1@; }", "TTT", "TTT"),
    Scope("early-shadow", "selected",
          "tone = True\ndef render(tone=@False and tone@):\n    return tone",
          "let tone = true; function render(tone = @false && tone@) { return tone; }", "F", "F"),
)


def observations(record, py):
    """Keep definition failures separate from the body of the no-default variant."""
    language = 0 if py else 1
    entry = record.read[language]
    assignment = "render = " if py else "const render = "
    head, tail = ("lambda tip=", ": tip") if py else ("(tip = ", ") => tip")
    end = "" if py else ";"
    for stage in ("create", "initialize", "capture"):
        if stage == "create":
            target = "@" + head + entry + tail + "@"
            table = "".join("!" if py and c == "!" else "T" for c in record.early)
        elif stage == "initialize":
            target = head + "@" + entry + "@" + tail
            table = record.early if py else record.late
        else:
            target = ("lambda: " if py else "() => ") + "@" + entry + "@"
            table = record.late
        text = "\n".join(s for s in (record.prepare[language], assignment + target + end,
                                     record.update[language]) if s)
        yield stage, text, table


def _position(language, body, stage):
    py = language == "python"
    timeline = stage in {"create", "initialize", "capture"}
    if py:
        start = "def gallery(x0, y0):\n    u = not not x0\n    v = not not y0\n" if timeline else "def gallery():\n"
        template = start + indent(body, "    ") + "\n    return render\n"
    else:
        params = "x0: boolean, y0: boolean" if language == "typescript" else "x0, y0"
        start = f"function gallery({params}) {{\n  const u = !!x0; const v = !!y0;\n" if timeline else "function gallery() {\n"
        template = start + indent(body, "  ") + "\n  return render;\n}\n"
    prefix, text, suffix = template.split("@")
    source = prefix + text + suffix
    a = len(prefix.encode())
    b = a + len(text.encode())
    root = prior._parser(language).parse(source.encode()).root_node
    node = root.named_descendant_for_byte_range(a, b)
    if root.has_error or not node or node.byte_range != (a, b) or node.text != text.encode() or not node.parent:
        raise ValueError("unmatched selected expression")
    if stage == "create":
        parent, field = ("assignment", "right") if py else ("variable_declarator", "value")
    elif stage == "capture":
        parent, field = ("lambda" if py else "arrow_function"), "body"
    elif stage == "argument":
        parent, field = "return_statement", None
    else:
        parent, field = {"python": ("default_parameter", "value"), "javascript": ("assignment_pattern", "right"),
                         "typescript": ("required_parameter", "value")}[language]
    actual = node.parent.child_by_field_name(field) if field else node.parent.named_child(0)
    if node.parent.type != parent or actual != node:
        raise ValueError("incorrect expression role")
    item = dict(language=language, file=prior.FILES[language], source=source,
                span=[a, b], line=node.start_point.row + 1)
    return dict(id=prior._digest(item), **item), node.parent.type


def label(table):
    if not table or set(table) - set("TF!"):
        raise ValueError("bad temporal table")
    outcomes = set(table) - {"!"}
    if not outcomes:
        return "abrupt", "unknown"
    if len(outcomes) == 2:
        return "mixed", "unknown"
    return ("normal" if "!" in table else "closed",
            "always-true" if "T" in table else "always-false")


def corpus():
    inputs, labels, seen = [], [], set()

    def add(language, name, stage, source, table, **extra):
        item, parent = _position(language, source, stage)
        if item["id"] in seen:
            raise ValueError("duplicate position")
        seen.add(item["id"])
        group, verdict = label(table)
        inputs.append(item)
        labels.append(dict(id=item["id"], case=name, stage=stage, parent=parent, table=table,
                           group=group, verdict=verdict, **extra))

    for language in LANGUAGES:
        py = language == "python"
        for record in _TIMES:
            if len(record.early) != 4 or len(record.late) != 4:
                raise ValueError("missing input combination")
            for stage, body, table in observations(record, py):
                add(language, record.name, stage, body, table, pythonDefault=record.early,
                    afterReturn=record.late)
        for scope in _SCOPES:
            table = scope.python if py else scope.ecma
            if len(table) != (1 if scope.stage == "selected" else 3):
                raise ValueError("bad parameter witnesses")
            add(language, scope.name, scope.stage, scope.py if py else scope.js, table)
    return inputs, labels


def predict(inputs, inspector_class):
    if prior._digest(inputs) != INPUTS:
        raise ValueError("changed inputs")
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
        raise ValueError("frozen digest mismatch")
    groups, languages, stages = (defaultdict(Counter) for _ in range(3))
    records, cases = [], defaultdict(dict)
    for query, expected, row in zip(inputs, labels, run["rows"], strict=True):
        if query["id"] != expected["id"] or query["id"] != row.get("id"):
            raise ValueError("changed order or position")
        status = prior.project(query, expected, row.get("answer"))
        group, stage, language = expected["group"], expected["stage"], query["language"]
        groups[group][status] += 1
        languages[language + "/" + group][status] += 1
        stages[stage + "/" + group][status] += 1
        cases[language + "/" + expected["case"]][stage] = status
        records.append(dict(id=query["id"], group=group, verdict=expected["verdict"], status=status))
    return dict(groups=groups, languages=languages, stages=stages, cases=cases, details=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "predict", "score"):
        command = commands.add_parser(name)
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
        print(prior.encode(prior.totals(inputs, labels)).decode().strip())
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
