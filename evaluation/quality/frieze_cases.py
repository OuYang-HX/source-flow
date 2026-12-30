"""Hand-labelled, deterministic integer drawing examples."""

import hashlib
import json


# Extension, header, declaration, terminator, closing line.
_FORMATS = {
    "java": ("java", "class Drawing { static int draw() {", "int {}", ";", "} }"),
    "python": ("py", "def draw():", "{}", "", ""),
    "javascript": ("js", "function draw() {", "const {}", ";", "}"),
    "typescript": ("ts", "function draw(): number {", "const {}: number", ";", "}"),
    "tsx": ("tsx", "function draw(): number {", "const {}: number", ";", "}"),
    "arkts": ("ets", "function draw(): number {", "let {}: number", ";", "}"),
    "c": ("c", "int draw(void) {", "int {}", ";", "}"),
    "cpp": ("cpp", "int draw() {", "int {}", ";", "}"),
    "go": ("go", "package drawing\n\nfunc draw() int {", "var {} int", "", "}"),
    "rust": ("rs", "fn draw() -> i32 {", "let {}", ";", "}"),
}

# Bind expressions in order to the listed variables. Each family supplies
# an initial drawing and two alternatives with independently recorded values.
_PROGRAMS = {
    "calibration": {
        "constant": ("width", (("6",), 6), (("9",), 9), (("4 + 2",), 6)),
        "copy": ("edge width", (("7", "edge"), 7),
                 (("3", "edge"), 3), (("8 - 1", "edge"), 7)),
        "extend": ("edge width", (("5", "edge + 3"), 8),
                   (("5", "edge + 2"), 7), (("6", "edge + 2"), 8)),
        "trim": ("edge width", (("9", "edge - 4"), 5),
                 (("8", "edge - 4"), 4), (("7", "edge - 2"), 5)),
    },
    "heldout": {
        "relay": ("edge span width", (("4", "edge", "span"), 4),
                  (("8", "edge", "span"), 8), (("6 - 2", "edge", "span"), 4)),
        "join": ("left right width", (("2", "5", "left + right"), 7),
                 (("3", "5", "left + right"), 8), (("4", "3", "left + right"), 7)),
        "offset": ("edge span width", (("6", "edge + 2", "span - 3"), 5),
                   (("6", "edge + 2", "span - 1"), 7), (("6", "edge + 4", "span - 5"), 5)),
        "fork": ("edge outer inner width",
                 (("5", "edge + 2", "edge - 1", "outer - inner"), 3),
                 (("5", "edge + 3", "edge - 1", "outer - inner"), 4),
                 (("8", "edge + 2", "edge - 1", "outer - inner"), 3)),
    },
}

_PROJECTIONS = {
    "calibration": {
        "literal": ("", ("6", 6), ("7", 7), ("06", 6)),
        "sum": ("", ("3 + 4", 7), ("3 + 5", 8), ("2 + 5", 7)),
        "difference": ("", ("9 - 2", 7), ("8 - 2", 6), ("8 - 1", 7)),
        "group": ("", ("(5)", 5), ("(4)", 4), ("( 5 )", 5)),
    },
    "heldout": {
        "chain": ("", ("3 + 4 - 2", 5), ("3 + 4 - 1", 6), ("4 + 4 - 3", 5)),
        "deduct": ("", ("9 - (2 + 3)", 4), ("9 - (2 + 4)", 3), ("9 - (1 + 4)", 4)),
        "restore": ("", ("4 + (6 - 3)", 7), ("4 + (6 - 2)", 8), ("4 + (5 - 2)", 7)),
        "balance": ("", ("(4 + 5) - (3 + 1)", 5), ("(4 + 5) - (3 + 2)", 4),
                    ("(4 + 6) - (3 + 2)", 5)),
    },
}


def _snapshot(language, names, reading):
    expressions, value = reading
    if language == "sql":
        prefix, selected, suffix = "SELECT ", expressions, ";\n"
    else:
        _, header, declaration, terminator, closing = _FORMATS[language]
        variables = names.split()
        lines = [header]
        for name, expr in zip(variables, expressions, strict=True):
            lines.append(f"    {declaration.format(name)} = {expr}{terminator}")
        prefix = "\n".join(lines) + "\n    return "
        selected = variables[-1]
        suffix = terminator + "\n" + (closing + "\n" if closing else "")
    start = len(prefix.encode())
    return dict(source=prefix + selected + suffix, start=start,
                end=start + len(selected.encode()), value=value)


def _digest(data):
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((payload + "\n").encode()).hexdigest()


def cases():
    """Return fresh pairs sorted by identifier."""
    rows = []
    for language in [*_FORMATS, "sql"]:
        sql = language == "sql"
        extension = "sql" if sql else _FORMATS[language][0]
        for split, families in (_PROJECTIONS if sql else _PROGRAMS).items():
            for key, (names, initial, *targets) in families.items():
                family = ("sql-" if sql else "draw-") + key
                for target in targets:
                    before = _snapshot(language, names, initial)
                    after = _snapshot(language, names, target)
                    token = _digest([before["source"], after["source"]])[:16]
                    rows.append(dict(
                        id=f"frieze-{language}-{token}",
                        language=language, file=f"Drawing.{extension}",
                        family=family, split=split,
                        expected="equal" if initial[1] == target[1] else "changed",
                        before=before, after=after,
                    ))
    return sorted(rows, key=lambda row: row["id"])


def registration():
    """Fingerprint complete rows, unlabelled inputs and isolated answers."""
    rows = cases()
    inputs, labels = [], []
    for row in rows:
        item = row.copy()
        label = dict(id=row["id"], expected=item.pop("expected"))
        for side in ("before", "after"):
            item[side] = row[side].copy()
            label[side] = item[side].pop("value")
        inputs.append(item)
        labels.append(label)
    return dict(cases=_digest(rows), inputs=_digest(inputs), labels=_digest(labels))
