"""Fixed drawing arithmetic examples. Source strings are data only."""
import hashlib
import json

# Each word is an outside-in chain. Separate words are added.
# Columns give the expression, design list and distracting call chain.
_PLANS = {
    "calibration": (
        ("", "A", "A"),
        ("A", "", "B"),
        ("C", "CD", "C"),
        ("D", "C", "D"),
        ("A A", "A", "B"),
        ("C C", "D", "C"),
        ("A B", "AB", "A"),
        ("C D", "C", "D"),
        ("AC", "ACD", "C"),
        ("CA", "C", "B"),
        ("CE", "CE", "F"),
        ("E C", "DE", "C"),
        ("A C E", "ACE", "F"),
        ("C A C", "AB", "D"),
        ("AB A", "AB", "B"),
        ("CD C", "D", "C"),
        ("?", "A", "B"),
        ("C ?", "CD", "C"),
    ),
    "holdout": (
        ("AAA", "B", "AB"),
        ("CDC", "CD", "D"),
        ("ACE", "AC", "F"),
        ("ECA", "ACEF", "A"),
        ("AB BA", "B", "A"),
        ("CD DC", "CD", "D"),
        ("C E C E", "CF", "E"),
        ("A C A C", "AC", "B"),
        ("AE CD", "ACD", "F"),
        ("EA DC", "ACDE", "B"),
        ("A B C D", "ABC", "D"),
        ("C D E F", "CDEF", "F"),
        ("CAA B", "AC", "D"),
        ("ACC D", "ACD", "B"),
        ("CDE F E", "CDE", "E"),
        ("ABC C B", "ABCD", "A"),
        ("A? C", "AC", "D"),
        ("?E F C", "CEF", "D"),
    ),
}
_NAMES = dict(zip("ABCDEFHX?", "width height left right top bottom frame preview margin".split()))
_CLASSES = ("Canvas", "Edges", "Grid", "Brush")


def _module(key):
    return 3 if key == "?" else ("ABCDEF".index(key) // 2 if key in "ABCDEF" else 0)


def _make(lang, split, index, plan):
    expression, design, noise = plan
    java = lang == "java"
    modules = list(_CLASSES) if java else [s.lower() for s in _CLASSES]
    files = [s + (".java" if java else ".py") for s in modules]
    last = max(map(_module, (expression + design + noise).replace(" ", "").replace("?", "")))
    imported = sorted(set(expression + noise) - set(" AB"))
    alias = imported[0] if imported and index % 3 == 1 and not java else ""
    sources, defs, pending = {}, {}, []

    def emit(text):
        sources[file] += text

    def pos():
        return len(sources[file].encode())

    def chain(keys, record):
        if not keys:
            emit("x")
            return
        key = keys[0]
        name = "offset" if key == alias else _NAMES[key]
        if java and _module(key):
            name = modules[_module(key)] + "." + name
        span = [file, pos(), None]
        if record:
            pending.append((span, key))
        emit(name + "(")
        chain(keys[1:], record)
        emit(")")
        span[2] = pos()

    for m in range(last + 1):
        file = files[m]
        sources[file] = ""
        emit(("// " if java else "# ") + "画布尺寸\n")
        if java:
            emit("public class " + modules[m] + " {\n")
        elif not m:
            for key in imported:
                suffix = " as offset" if key == alias else ""
                emit(f"from {modules[_module(key)]} import {_NAMES[key]}{suffix}\n")
        for key in ("AXHB", "CD", "EF")[m]:
            emit("\n    " if java else "\n")
            start = pos()
            name = _NAMES[key]
            emit(f"public static int {name}(int x) {{\n        return " if java
                 else f"def {name}(x):\n    return ")
            if key in "HX":
                for i, word in enumerate((expression if key == "H" else noise).split()):
                    if i:
                        emit(" + ")
                    chain(word, key == "H")
                if key == "H" and not expression:
                    emit("x * 2")
            else:
                if key in "ACE":
                    emit(_NAMES[chr(ord(key) + 1)] + "(x) + 1")
                else:
                    emit(f"x + {ord(key) - 64}")
            if java:
                emit(";\n    }")
            defs[key] = [file, start, pos()]
            emit("\n")
        if java:
            emit("}\n")
    return dict(id=f"{lang}_{split}_{index:02}", language=lang,
                group="protection" if "?" in expression else "regular", split=split,
                sources=sources, caller=defs["H"], documented=[defs[k] for k in design],
                sites=[dict(span=s, target=defs.get(k)) for s, k in pending])


def frozen():
    return [_make(lang, split, i, plan)
            for lang in ("java", "python")
            for split, plans in _PLANS.items() for i, plan in enumerate(plans)]


def registration():
    def digest(data):
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()

    inputs = frozen()
    labels = [row.pop("sites") for row in inputs]
    return dict(count=len(inputs), input_sha256=digest(inputs), labels_sha256=digest(labels))
