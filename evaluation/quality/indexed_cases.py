"""Hand-labelled Ink identity at the final inspect() call."""

_TYPES = {
    "array": "Ink[]",
    "array-list": "ArrayList<Ink>",
    "linked-list": "LinkedList<Ink>",
    "map": "HashMap<String,Ink>",
}

# Each body starts with two fresh inks a and b and an empty container p.
# The two lists of cases are specified independently, including the truth rows.
_CALIBRATION = {
    "array": [
        ("must", [0, 1], "p[0] = a; Ink left = p[0]; Ink right = a;"),
        ("must", [0, 1], "Ink copy = b; p[1] = copy; p[0] = b; Ink left = p[0]; Ink right = p[1];"),
        ("may", [1], "p[0] = b; if (turn) { p[0] = a; } Ink left = a; Ink right = p[0];"),
        ("may", [0], "p[1] = a; Ink left = p[1]; if (turn) { p[1] = b; } Ink right = p[1];"),
        ("distinct", [], "p[0] = a; p[1] = b; Ink left = p[1]; Ink right = p[0];"),
        ("distinct", [], "p[1] = b; p[1] = a; Ink left = b; Ink right = p[1];"),
        ("unknown", None, "p[0] = blend(a, b); Ink left = p[0]; Ink right = a;"),
        ("unknown", None, "p[0] = a; p[1] = b; Ink left = b; Ink right = p[slot()];"),
    ],
    "array-list": [
        ("must", [0, 1], "p.add(b); Ink left = b; Ink right = p.get(0);"),
        ("must", [0, 1], "p.add(a); p.add(b); p.set(0, b); Ink left = p.get(1); Ink right = p.get(0);"),
        ("may", [0], "p.add(b); if (turn) { p.set(0, a); } Ink left = p.get(0); Ink right = b;"),
        ("may", [1], "p.add(a); p.add(b); if (turn) { p.set(1, a); } Ink left = p.get(0); Ink right = p.get(1);"),
        ("distinct", [], "p.add(a); Ink left = p.get(0); Ink right = b;"),
        ("distinct", [], "p.add(b); Ink left = p.get(0); p.set(0, a); Ink right = p.get(0);"),
        ("unknown", None, "p.add(choose(a, b)); Ink left = a; Ink right = p.get(0);"),
        ("unknown", None, "p.add(a); p.add(b); Ink left = p.get(index()); Ink right = b;"),
    ],
    "linked-list": [
        ("must", [0, 1], "p.add(a); Ink copy = p.get(0); Ink left = copy; Ink right = a;"),
        ("must", [0, 1], "p.add(b); p.add(b); Ink left = p.get(0); Ink right = p.get(1);"),
        ("may", [1], "p.add(b); Ink copy = a; if (turn) { p.set(0, copy); } Ink left = p.get(0); Ink right = a;"),
        ("may", [0], "p.add(a); p.add(a); if (turn) { p.set(0, b); } Ink left = p.get(1); Ink right = p.get(0);"),
        ("distinct", [], "p.add(a); p.add(b); Ink left = p.get(0); Ink right = p.get(1);"),
        ("distinct", [], "p.add(a); p.set(0, b); Ink left = a; Ink right = p.get(0);"),
        ("unknown", None, "p.add(a); p.set(0, tint(a)); Ink left = p.get(0); Ink right = a;"),
        ("unknown", None, "p.add(b); p.add(a); Ink left = a; Ink right = p.get(slot());"),
    ],
    "map": [
        ("must", [0, 1], 'p.put("rim", a); Ink left = a; Ink right = p.get("rim");'),
        ("must", [0, 1], 'p.put("sky", a); p.put("sky", b); Ink left = p.get("sky"); Ink right = b;'),
        ("may", [0], 'p.put("dot", b); if (turn) { p.put("dot", a); } Ink left = b; Ink right = p.get("dot");'),
        ("may", [1], 'p.put("x", a); p.put("y", b); if (turn) { p.put("x", b); } Ink left = p.get("x"); Ink right = p.get("y");'),
        ("distinct", [], 'p.put("rim", b); Ink left = p.get("rim"); Ink right = a;'),
        ("distinct", [], 'p.put("x", a); p.put("y", b); Ink left = p.get("y"); Ink right = p.get("x");'),
        ("unknown", None, 'p.put("sky", mix(a, b)); Ink left = p.get("sky"); Ink right = b;'),
        ("unknown", None, 'p.put("x", a); p.put("y", b); Ink left = a; Ink right = p.get(key());'),
    ],
}

_HELDOUT = {
    "array": [
        ("must", [0, 1], "p[0] = a; p[1] = a; if (turn) { p[0] = b; p[1] = b; } Ink left = p[0]; Ink right = p[1];"),
        ("must", [0, 1], "p[1] = b; Ink saved = p[1]; p[1] = a; p[0] = saved; Ink left = b; Ink right = p[0];"),
        ("may", [0], "p[1] = b; Ink copy = p[1]; p[0] = copy; if (turn) { p[1] = a; } Ink left = p[0]; Ink right = p[1];"),
        ("may", [1], "p[0] = a; Ink left = p[0]; p[0] = b; if (turn) { p[0] = left; } Ink right = p[0];"),
        ("distinct", [], "p[0] = a; p[1] = b; if (turn) { p[0] = b; p[1] = a; } Ink left = p[0]; Ink right = p[1];"),
        ("distinct", [], "p[1] = b; Ink saved = p[1]; p[1] = a; Ink left = p[1]; Ink right = saved;"),
        ("unknown", None, "p[0] = a; p[1] = b; p[slot()] = b; Ink left = p[0]; Ink right = p[1];"),
        ("unknown", None, "p[1] = a; Ink left = p[1]; Ink right = shade(left);"),
    ],
    "array-list": [
        ("must", [0, 1], "p.add(b); if (turn) { p.set(0, a); } Ink copy = p.get(0); p.add(copy); Ink left = p.get(0); Ink right = p.get(1);"),
        ("must", [0, 1], "p.add(a); Ink left = p.get(0); p.add(b); p.set(1, left); p.set(0, b); Ink right = p.get(1);"),
        ("may", [1], "p.add(b); p.add(a); Ink saved = p.get(1); p.set(1, b); if (turn) { p.set(0, saved); } Ink left = p.get(0); Ink right = saved;"),
        ("may", [0], "p.add(a); Ink left = p.get(0); if (turn) { p.set(0, b); } Ink copy = p.get(0); p.add(copy); Ink right = p.get(1);"),
        ("distinct", [], "p.add(b); p.add(a); if (turn) { p.set(1, b); p.set(0, a); } Ink left = p.get(1); Ink right = p.get(0);"),
        ("distinct", [], "p.add(a); Ink copy = p.get(0); p.add(copy); p.set(1, b); Ink left = p.get(0); Ink right = p.get(1);"),
        ("unknown", None, "p.add(a); p.add(b); p.set(slot(), a); Ink left = p.get(0); Ink right = p.get(1);"),
        ("unknown", None, "p.add(b); Ink left = p.get(0); Ink right = mix(left, a);"),
    ],
    "linked-list": [
        ("must", [0, 1], "p.add(a); p.add(b); if (turn) { p.set(0, b); } else { p.set(1, a); } Ink left = p.get(1); Ink right = p.get(0);"),
        ("must", [0, 1], "p.add(b); Ink saved = p.get(0); p.set(0, a); p.add(saved); Ink left = p.get(1); Ink right = b;"),
        ("may", [0], "p.add(b); p.add(a); Ink left = p.get(0); if (turn) { p.set(0, a); } else { p.set(1, left); } Ink right = p.get(1);"),
        ("may", [1], "p.add(a); Ink saved = p.get(0); p.add(b); if (turn) { p.set(1, saved); p.set(0, b); } Ink left = saved; Ink right = p.get(1);"),
        ("distinct", [], "p.add(b); p.add(b); if (turn) { p.set(1, a); } else { p.set(0, a); } Ink left = p.get(0); Ink right = p.get(1);"),
        ("distinct", [], "p.add(a); Ink saved = p.get(0); p.add(saved); p.set(0, b); Ink left = p.get(1); Ink right = p.get(0);"),
        ("unknown", None, "p.add(b); p.add(a); p.set(index(), b); Ink left = a; Ink right = p.get(1);"),
        ("unknown", None, "p.add(a); Ink saved = p.get(0); p.add(mix(saved, b)); Ink left = p.get(1); Ink right = saved;"),
    ],
    "map": [
        ("must", [0, 1], 'p.put("x", b); Ink saved = p.get("x"); p.put("y", saved); p.put("x", a); Ink left = p.get("y"); Ink right = b;'),
        ("must", [0, 1], 'p.put("x", a); p.put("y", a); if (turn) { p.put("y", b); p.put("x", b); } Ink left = p.get("y"); Ink right = p.get("x");'),
        ("may", [1], 'p.put("rim", b); Ink left = p.get("rim"); p.put("rim", a); if (turn) { p.put("rim", left); } Ink right = p.get("rim");'),
        ("may", [0], 'p.put("x", b); Ink copy = p.get("x"); p.put("y", copy); if (turn) { p.put("x", a); } Ink left = p.get("x"); Ink right = p.get("y");'),
        ("distinct", [], 'p.put("x", b); p.put("y", b); if (turn) { p.put("x", a); } else { p.put("y", a); } Ink left = p.get("x"); Ink right = p.get("y");'),
        ("distinct", [], 'p.put("sky", a); Ink left = p.get("sky"); p.put("sky", b); Ink right = p.get("sky");'),
        ("unknown", None, 'p.put("x", a); p.put("y", b); p.put(key(), b); Ink left = p.get("x"); Ink right = b;'),
        ("unknown", None, 'p.put("rim", a); Ink left = p.get("rim"); Ink right = blend(left, b);'),
    ],
}


def cases() -> list[dict]:
    result = []
    for split, groups in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for family, items in groups.items():
            kind = _TYPES[family]
            header = "" if family == "array" else f"import java.util.{kind.split('<')[0]};\n"
            constructor = "Ink[2]" if family == "array" else kind + "()"
            for number, (expected, rows, body) in enumerate(items, 1):
                prefix = (
                    header + "class Canvas {\n"
                    "    static void inspect(){}\n"
                    "    static void paint(boolean turn){\n"
                    "        Ink a = new Ink();\n"
                    "        Ink b = new Ink();\n"
                    f"        {kind} p = new {constructor};\n"
                    f"        {body}\n"
                    "        "
                )
                start = len(prefix.encode("utf-8"))
                call = "inspect()"
                source = prefix + call + ";\n    }\n}\n"
                result.append({
                    "id": f"indexed-{family}-{split}-{number:02d}",
                    "family": family, "split": split, "file": "Canvas.java",
                    "files": {"Ink.java": "class Ink {}\n", "Canvas.java": source},
                    "start": start, "end": start + len(call),
                    "expected": expected,
                    "equalRows": None if rows is None else rows.copy(),
                })
    return result
