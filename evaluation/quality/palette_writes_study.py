"""Frozen teaching observations of writes by an explicitly designated role."""
from collections import Counter

from . import palette_writes_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "palette_writes"
MODELS = {"reachable": 471}
EXTENSIONS = {"java": "java", "python": "py", "javascript": "js", "typescript": "ts",
              "tsx": "tsx", "arkts": "ets", "go": "go"}
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext in EXTENSIONS.values()}


def _reference(main, edit, tint=()):
    """Interpret only the card notation. Keep the original objects alive at seal."""
    sealed, hits, unresolved = [], [], []

    def collect(value):
        if isinstance(value, list) and not any(value is old for old in sealed):
            sealed.append(value)
            for child in value:
                collect(child)

    def walk(steps, env, editor):
        def read(value):
            if value.isdecimal():
                return int(value)
            if value.startswith("["):
                return [read(part) for part in value[1:-1].split(", ")]
            if "[" in value:
                return env[value[0]][int(value[2])]
            return env[value]

        for step in steps:
            lhs, assign, rhs = step.partition(" = ")
            if assign:
                if "[" in lhs:
                    obj = env[lhs[0]]
                    if editor and any(obj is old for old in sealed):
                        hits.append(step)
                    obj[int(lhs[2])] = read(rhs)
                else:
                    env[lhs] = read(rhs)
                continue
            name, arg = step[:-1].split("(")
            if name == "seal":
                collect(env[arg])
            elif name in ("edit", "tint"):
                walk(edit if name == "edit" else tint, {"p": env[arg]}, editor or name == "edit")
            else:
                unresolved.append(name)

    walk(main, {}, False)
    return "unknown" if unresolved else "present" if hits else "absent"


def render(lang, main, edit, tint=()):
    py, go, java = lang == "python", lang == "go", lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    end = "" if py or go else ";"
    depths = {"draw": 0}

    def array(depth):
        if go:
            return "[]" * depth + "int"
        return ("number" if typed else "int") + "[]" * depth

    def function(name, steps):
        depth = depths[name]
        env = {"p": depth} if depth else {}
        arg = "p" if depth else ""
        if py:
            head = f"def {name}({arg}):"
        elif go:
            param = "p " + array(depth) if depth else ""
            head = f"func {name}({param}) {{"
        elif java:
            param = array(depth) + " p" if depth else ""
            head = f"static void {name}({param}) {{"
        else:
            param = "p: " + array(depth) if typed and depth else arg
            head = f"function {name}({param})" + (": void" if typed else "") + " {"
        lines = [head]
        for step in steps:
            lhs, assign, rhs = step.partition(" = ")
            if not assign:
                callee, actual = step[:-1].split("(")
                _check(depths.setdefault(callee, env[actual]) == env[actual], "inconsistent palette type")
            elif "[" not in lhs:
                if rhs.startswith("["):
                    items = rhs[1:-1]
                    first = items.split(", ")[0]
                    size = 1 if first.isdecimal() else env[first] + 1
                    if java or go:
                        rhs = ("new " if java else "") + array(size) + "{" + items + "}"
                else:
                    size = env[rhs[0]] - rhs.count("[")
                if lhs not in env:
                    env[lhs] = size
                    if go:
                        assign = " := "
                    elif java:
                        lhs = array(size) + " " + lhs
                    elif not py:
                        lhs = "let " + lhs + (": " + array(size) if typed else "")
                else:
                    _check(env[lhs] == size, "inconsistent palette rebinding")
                step = lhs + assign + rhs
            lines.append("    " + step + end)
        if not py:
            lines.append("}")
        return "\n".join(lines)

    draw = function("draw", (*main, "emit(a)"))
    functions = [function("edit", edit)]
    if tint:
        functions.insert(0, function("tint", tint))
    text = "\n\n".join([*functions, draw]) + "\n"
    if java:
        text = "class Board {\n" + text + "}\n"
    if go:
        text = "package board\n" + text
    _check(text.count("seal(a)") == text.count("emit(a)") == 1, "palette marker count")
    start = text.encode().index(b"emit(a)")
    return text, start, start + len(b"emit(a)")


def tasks():
    rows, counts = {}, Counter()
    for split, cards in palette_writes_cards.cards().items():
        for name, label, *plan in cards:
            _check(_reference(*plan) == label, "palette write label: " + name)
            counts[split, label] += 1
            for lang, ext in EXTENSIONS.items():
                source, start, end = render(lang, *plan)
                key = "-".join(("reachable", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="reachable", split=split,
                                 fact="object_writes", expected=label,
                                 options=dict(marker="seal", writer="edit", helpers="locals"),
                                 group="protection" if label == "unknown" else "regular")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed palette inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 140,
           "repeated palette example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and bool(f["matchingWrites"]) == (f["comparison"] == "present")
            and f["marker"]["protected"] and all(
                f["writes"][i]["inRole"] and f["writes"][i]["afterMarker"]
                and f["writes"][i]["target"] in f["marker"]["protected"] for i in f["matchingWrites"]))


trial = site_trial.Trial(script=__file__, dependencies=(palette_writes_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="object-writes", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
