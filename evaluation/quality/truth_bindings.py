"""Blind classroom protocol for local reads and conditional truth evidence."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict

from . import truth_oracle as prior


LANGUAGES = ("python", "javascript", "typescript", "tsx")
INPUTS = "e9eb9aa0cccd7a4c0ee64d0f371007e831446497ec6517eb53d511469a99ab22"
LABELS = "6d5159ae2e2423642fcf21ac1f8fb79578e7375d0ac1682da4627c737bcbd733"

# TF describe the truth of the value read. ! denotes failure *at the read*.
_PY_SCOPES = {
    "parameter": ("TF", "def paint(brush):\n    swatch = @\n"),
    "rest": ("TF", "def paint(*brush):\n    swatch = @\n"),
    "captured": ("TF", "def paint(brush):\n    def crop():\n        swatch = @\n    return crop\n"),
    "shadow-parameter": ("TF", "brush = 0\ndef paint(brush):\n    swatch = @\n"),
    "unreached": ("TF", "def paint(brush):\n    if False:\n        swatch = @\n"),
    "free-function": ("TF!", "def paint():\n    swatch = @\n"),
    "free-script": ("TF!", "swatch = @\n"),
    "shadow-local": ("!", "brush = 1\ndef paint():\n    swatch = @\n    brush = 2\n"),
    "deleted": ("!", "def paint(brush):\n    del brush\n    swatch = @\n"),
    "delete-branch": ("TF!", "def paint(brush, gate):\n    if gate:\n        del brush\n    swatch = @\n"),
    "assign-branch": ("TF!", "def paint(tone, gate):\n    if gate:\n        brush = tone\n    swatch = @\n"),
    "rebound": ("F", "def paint(brush):\n    del brush\n    brush = 0\n    swatch = @\n"),
    "shadow-fixed": ("T", "brush = 0\ndef paint():\n    brush = 5\n    swatch = @\n"),
}

_JS_SCOPES = {
    "parameter": ("TF", "function paint(brush) { const swatch = @; }\n"),
    "rest": ("T", "function paint(...brush) { const swatch = @; }\n"),
    "captured": ("TF", "function paint(brush) { function crop() { const swatch = @; } return crop; }\n"),
    "shadow-parameter": ("TF", "const brush = 0;\nfunction paint(brush) { const swatch = @; }\n"),
    "unreached": ("TF", "function paint(brush) { if (false) { const swatch = @; } }\n"),
    "free-function": ("TF!", "function paint() { const swatch = @; }\n"),
    "free-script": ("TF!", "const swatch = @;\n"),
    "shadow-local": ("!", "function paint(brush) { { const swatch = @; let brush = 2; } }\n"),
    "let-ready": ("F", "function paint(brush) { { let brush; const swatch = @; } }\n"),
    "hoisted": ("F", "const brush = 7;\nfunction paint() { const swatch = @; var brush = 2; }\n"),
    "shadow-fixed": ("T", "function paint(brush) { { const brush = 5; const swatch = @; } }\n"),
    "deleted-property": ("F", "function paint() { const pad = {ink: true}; delete pad.ink; const swatch = @; }\n"),
    "delete-property-branch": ("TF", "function paint(gate) { const pad = {ink: true}; "
                                     "if (gate) delete pad.ink; const swatch = @; }\n"),
}

# Manual columns in true, false, failed-read order. The table maps a
# prospective read to the final truth or exception, including deferred reads.
_PROBES = (
    ("direct", "TF!", "$", "$"),
    ("container", "TT!", "[$, 0]", "[$, 0]"),
    ("membership", "FF!", "$ in ()", "2 in [$]"),
    ("lookup", "TT!", "('ink', $)[0]", "['ink', $][0]"),
    ("choice", "FF!", "0 if $ else ''", "$ ? 0 : ''"),
    ("normal-only", "T!!", "'dot' if $ else (8 // 0)", "$ ? 'dot' : null.ink"),
    ("normal-only", "!F!", "({}['x']) if $ else 0", "$ ? null.ink : 0"),
    ("skipped", "TTT", "'ink' or $", "'ink' || $"),
    ("skipped", "FFF", "0 and $", "0 && $"),
    ("deferred", "TTT", "lambda: $", "() => $"),
    ("negate", "FT!", "not $", "!$"),
    ("eager", "!!!", "[$, 2 // 0]", "[$, null.ink]"),
)

# Additional paired controls use a bound ordinary parameter. All operations
# are on fresh built-in containers; no operator method is supplied by a caller.
_CONTROLS = (
    ("empty", "TT", "4 not in []", "[].length === 0"),
    ("empty", "FF", "4 in ()", "2 in []"),
    ("empty", "FF", "{6} - {6}", "[].length"),
    ("empty", "TT", "not ({3, 4} - {4, 3})", "!([][5])"),
    ("member", "TT", "'ink' in {'ink': brush}", "'ink' in {ink: brush}"),
    ("member", "FF", "'paper' in {'ink': brush}", "'paper' in {ink: brush}"),
    ("subscript", "TF", "(brush,)[0]", "[brush][0]"),
    ("subscript", "FF", "{'ink': 0}['ink']", "({ink: 0}).ink"),
    ("subscript", "TT", "{'ink': 3}['ink']", "({ink: 3})['ink']"),
    ("choice", "TT", "5 if brush else [0]", "brush ? [] : {}"),
    ("choice", "FF", "[] if brush else {}", "brush ? null : 0"),
    ("choice", "FT", "0 if brush else 'ink'", "brush ? 0 : 'ink'"),
    ("choice", "!!", "8 // 0 if brush else {}['x']", "brush ? null.ink : null.paper"),
    ("choice", "!T", "[][4] if brush else 7", "brush ? null.ink : 7"),
    ("choice", "F!", "0 if brush else [][4]", "brush ? 0 : null.ink"),
    ("skipped", "TT", "3 or [][4]", "3 || null.ink"),
    ("skipped", "FF", "'' and [][4]", "'' && null.ink"),
)
_DIFFERENT = (
    ("subscript", "!!", "[][4]", "FF", "[][4]"),
    ("subscript", "!!", "{}['ochre']", "FF", "({})['ochre']"),
    ("subscript", "!!", "[4][1]", "FF", "[4][1]"),
    ("boolean", "FT", "not ([3] if brush else [])", "FF", "!(brush ? [3] : [])"),
)


def classify(reads, outcomes):
    if not reads or len(set(reads)) != len(reads) or set(reads) - set("TF!"):
        raise ValueError("invalid read states")
    if len(outcomes) != len(reads) or set(outcomes) - set("TF!"):
        raise ValueError("invalid outcome states")
    # The earlier projection uses exactly three columns. Repeating an already
    # witnessed outcome does not add a value or a failure to the domain.
    return prior.label(outcomes.ljust(3, outcomes[-1]))


def cases(language):
    py = language == "python"
    scopes = _PY_SCOPES if py else _JS_SCOPES
    for scope, (reads, template) in scopes.items():
        name = "pad.ink" if "property" in scope else "brush"
        for family, table, python, js in _PROBES:
            text = (python if py else js).replace("$", name)
            vector = "".join(table["TF!".index(read)] for read in reads)
            yield scope, family, reads, vector, template, text
    reads, template = scopes["parameter"]
    for family, vector, python, js in _CONTROLS:
        yield "control", family, reads, vector, template, python if py else js
    for family, py_vector, python, js_vector, js in _DIFFERENT:
        vector, text = (py_vector, python) if py else (js_vector, js)
        yield "control", family, reads, vector, template, text


def select(language, template, text):
    prefix, suffix = template.split("@")
    source = prefix + text + suffix
    data = source.encode()
    a = len(prefix.encode())
    b = a + len(text.encode())
    root = prior._parser(language).parse(data).root_node
    node = root.named_descendant_for_byte_range(a, b)
    field = "right" if language == "python" else "value"
    if (root.has_error or not node or node.byte_range != (a, b) or node.text != text.encode()
            or not node.parent or node.parent.child_by_field_name(field) != node):
        raise ValueError("invalid target expression")
    item = dict(language=language, file=prior.FILES[language], source=source,
                line=node.start_point.row + 1, span=[a, b])
    return dict(id=prior._digest(item), **item)


def corpus():
    inputs, labels, seen = [], [], set()
    for language in LANGUAGES:
        for scope, family, reads, outcomes, template, text in cases(language):
            query = select(language, template, text)
            if query["id"] in seen:
                raise ValueError("duplicate query")
            seen.add(query["id"])
            group, verdict = classify(reads, outcomes)
            absent = outcomes[reads.index("!")] if scope.startswith("free-") else None
            expected = dict(id=query["id"], scope=scope, family=family, reads=reads,
                            outcomes=outcomes, absent=absent, group=group, verdict=verdict)
            inputs.append(query)
            labels.append(expected)
    return inputs, labels


def predict(inputs, inspector_class):
    if prior._digest(inputs) != INPUTS:
        raise ValueError("input digest mismatch")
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
        raise ValueError("panel digest mismatch")
    groups, languages, scopes, families, free = (defaultdict(Counter) for _ in range(5))
    rows = []
    for item, expected, record in zip(inputs, labels, run["rows"], strict=True):
        if item["id"] != record.get("id") or expected["id"] != item["id"]:
            raise ValueError("row identity mismatch")
        status = prior.project(item, expected, record.get("answer"))
        group, scope = expected["group"], expected["scope"]
        groups[group][status] += 1
        languages[item["language"] + "/" + group][status] += 1
        scopes[scope + "/" + group][status] += 1
        families[expected["family"] + "/" + group][status] += 1
        if expected["absent"] is not None:
            free[scope + "/" + expected["absent"] + "/" + group][status] += 1
        rows.append(dict(id=item["id"], group=group, scope=scope, verdict=expected["verdict"], status=status))
    return dict(groups=groups, languages=languages, scopes=scopes, families=families,
                freeAbsent=free, details=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    for mode in ("freeze", "predict", "score"):
        command = modes.add_parser(mode)
        command.add_argument("--inputs", required=True)
        if mode != "predict":
            command.add_argument("--labels", required=True)
        if mode != "freeze":
            command.add_argument("--predictions", required=True)
        if mode == "score":
            command.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.action == "freeze":
        inputs, labels = corpus()
        if (prior._digest(inputs), prior._digest(labels)) != (INPUTS, LABELS):
            raise ValueError("frozen rows changed")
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
