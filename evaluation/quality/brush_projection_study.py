"""Supplementary observations of local optional-brush projections."""
from collections import Counter
from itertools import product

from . import brush_projection_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "brush_projection"
MODELS = {"projection": 690}
EXTENSIONS = {"java": "java", "python": "py", "javascript": "js", "typescript": "ts",
              "tsx": "tsx", "arkts": "ets", "go": "go", "c": "c", "cpp": "cpp", "rust": "rs"}
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext in EXTENSIONS.values()}


def _test(guard, env):
    mode, name = guard.split()
    _check(mode in ("some", "none"), "unexpected brush test")
    return env[name] == (mode == "some")


def _counts(shade, frame, result, skip):
    helpers = {"shade": shade, "frame": frame}

    def project(expr, env):
        if expr in env:
            return env[expr]
        name, params = expr[:-1].split("(")
        if name not in helpers:
            return None
        left, right = params.split(", ")
        local = {"u": env[left], "v": env[right]}
        body = helpers[name]
        if isinstance(body, tuple):
            test, yes, no = body
            body = yes if _test(test, local) else no
        return project(body, local)

    reached = missing = 0
    for b, c in product((False, True), repeat=2):
        env = dict(b=b, c=c)
        env["a"] = project(result, env)
        if env["a"] is None:
            return None
        if skip and _test(skip, env):
            continue
        reached += 1
        missing += not env["a"]
    _check(reached > 0, "unreachable projection")
    return reached, missing


def _header(lang, name):
    helper = name != "draw"
    names = ("u", "v") if helper else ()
    if lang == "python":
        return f"def {name}({', '.join(names)}):"
    if lang == "javascript":
        return f"function {name}({', '.join(names)}) {{"
    if lang == "go":
        params = ", ".join(n + " *int" for n in names)
        result = " *int" if helper else ""
        return f"func {name}({params}){result} {{"
    if lang == "rust":
        params = ", ".join(n + ": Option<i32>" for n in names)
        result = " -> Option<i32>" if helper else ""
        return f"fn {name}({params}){result} {{"
    if lang in ("c", "cpp", "java"):
        kind = "Object " if lang == "java" else "int *"
        prefix = "static " if lang == "java" else ""
        params = ", ".join(kind + n for n in names) or ("void" if lang == "c" else "")
        return prefix + (kind if helper else "void ") + name + "(" + params + ") {"
    params = ", ".join(n + ": Object | null" for n in names)
    result = "Object | null" if helper else "void"
    return f"function {name}({params}): {result} {{"


def _guard(lang, test):
    mode, name = test.split()
    some = mode == "some"
    if lang == "python":
        return name + (" is not None" if some else " is None")
    if lang == "rust":
        return name + (".is_some()" if some else ".is_none()")
    null = {"go": "nil", "c": "0", "cpp": "nullptr"}.get(lang, "null")
    op = "!=" if some else "=="
    if lang in ("javascript", "typescript", "tsx", "arkts"):
        op += "="
    expr = f"{name} {op} {null}"
    return expr if lang == "go" else "(" + expr + ")"


def render(lang, shade, frame, result, skip):
    py = lang == "python"
    end = "" if py or lang == "go" else ";"
    lines = []
    if lang == "java":
        lines.append("class Board {")
    if lang == "go":
        lines.append("package board")

    def early(test, value=""):
        lines.append("    if " + _guard(lang, test) + (":" if py else " {"))
        lines.append("        return" + (" " + value if value else "") + end)
        if not py:
            lines.append("    }")

    for name, body in (("shade", shade), ("frame", frame)):
        if body is None:
            continue
        lines.append(_header(lang, name))
        if isinstance(body, tuple):
            test, yes, body = body
            early(test, yes)
        lines.append("    return " + body + end)
        if not py:
            lines.append("}")
        lines.append("")
    lines.append(_header(lang, "draw"))
    prefix = {"python": "", "java": "Object ", "c": "int *", "cpp": "int *", "go": ""}.get(lang, "let ")
    annotation = ": Object | null" if lang in ("typescript", "tsx", "arkts") else ""
    assign = " := " if lang == "go" else " = "
    for var, value in (("b", "pick()"), ("c", "pick()"), ("a", result)):
        lines.append("    " + prefix + var + annotation + assign + value + end)
    if skip:
        early(skip)
    lines.append("    emit(a)" + end)
    if not py:
        lines.append("}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    _check(source.count("emit(a)") == 1 and source.count("pick()") == 2, "unexpected projection calls")
    start = source.encode().index(b"emit(a)")
    return source, start, start + len(b"emit(a)")


def tasks():
    counts, rows = Counter(), {}
    for split, cards in brush_projection_cards.cards().items():
        for name, *plan, hand in cards:
            _check(_counts(*plan) == hand, "projection counts: " + name)
            reached, missing = hand if hand is not None else (None, None)
            label = "unknown" if hand is None else "present" if missing else "absent"
            counts[split, label] += 1
            for lang, ext in EXTENSIONS.items():
                source, start, end = render(lang, *plan)
                key = "-".join(("projection", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="projection", split=split,
                                 fact="optional_value", options=dict(provider="pick", argument=0, helpers="local"),
                                 expected=label, reachedCount=reached, missingCount=missing,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 2), ("absent", 2), ("unknown", 1))},
           "changed projection inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 100,
           "repeated projection source")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and f["reachedCount"] == c["reachedCount"] and f["missingCount"] == c["missingCount"])


trial = site_trial.Trial(script=__file__, dependencies=(brush_projection_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="optional-value", tasks=tasks,
                         witness=witness, root=ROOT, include=lambda row: False)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
