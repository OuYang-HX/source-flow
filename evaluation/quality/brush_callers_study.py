"""Independent input routes to a single optional brush observation."""
from collections import Counter
from itertools import product

from . import brush_callers_cards, brush_projection_study as projection, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "brush_callers"
MODELS = {"callers": 690}
RULES = projection.RULES


def _counts(roots, relay, exits):
    def skip(test, env):
        if test is None:
            return False
        mode, name = test.split()
        _check(mode in ("some", "none"), "unexpected brush guard")
        return env[name] == (mode == "some")

    reached = missing = 0
    for root in roots:
        route = [(root, "uv"), (relay, "pq")] if relay else [(root, "pq")]
        for a, b in product((False, True), repeat=2):
            env = dict(a=a, b=b)
            for (test, first, second), params in route:
                if skip(test, env):
                    break
                if "(" in first or "(" in second:
                    return None
                env = {params[0]: env[first], params[1]: env[second]}
            else:
                if not any(skip(test, env) for test in exits):
                    reached += 1
                    missing += not env["p"]
    _check(reached > 0, "unreachable brush call")
    return reached, missing


def _header(lang, name, params):
    if lang == "python":
        return f"def {name}({', '.join(params)}):"
    if lang == "javascript":
        return f"function {name}({', '.join(params)}) {{"
    if lang == "go":
        return "func " + name + "(" + ", ".join(p + " *int" for p in params) + ") {"
    if lang == "rust":
        return "fn " + name + "(" + ", ".join(p + ": Option<i32>" for p in params) + ") {"
    if lang in ("c", "cpp", "java"):
        kind = "Object " if lang == "java" else "int *"
        prefix = "static " if lang == "java" else ""
        args = ", ".join(kind + p for p in params) or ("void" if lang == "c" else "")
        return prefix + "void " + name + "(" + args + ") {"
    args = ", ".join(p + ": Object | null" for p in params)
    return f"function {name}({args}): void {{"


def render(lang, roots, relay, exits):
    py = lang == "python"
    end = "" if py or lang == "go" else ";"
    lines = []
    if lang == "java":
        lines.append("class Board {")
    if lang == "go":
        lines.append("package board")

    def early(test):
        lines.append("    if " + projection._guard(lang, test) + (":" if py else " {"))
        lines.append("        return" + end)
        if not py:
            lines.append("    }")

    def complete(call):
        lines.append("    " + call + end)
        if not py:
            lines.append("}")
        lines.append("")

    def forward(target, step):
        test, first, second = step
        if test:
            early(test)
        complete(f"{target}({first}, {second})")

    lines.append(_header(lang, "paint", "pq"))
    for test in exits:
        early(test)
    complete("emit(p)")
    if relay:
        lines.append(_header(lang, "layer", "uv"))
        forward("paint", relay)
    for name, step in zip(("draw", "sketch")[:len(roots)], roots, strict=True):
        lines.append(_header(lang, name, ""))
        for local in ("a", "b"):
            prefix = {"python": "", "go": "", "java": "Object ", "c": "int *",
                      "cpp": "int *"}.get(lang, "let ")
            annotation = ": Object | null" if lang in ("typescript", "tsx", "arkts") else ""
            assign = " := " if lang == "go" else " = "
            lines.append("    " + prefix + local + annotation + assign + "pick()" + end)
        forward("layer" if relay else "paint", step)
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    _check(source.count("emit(p)") == 1 and source.count("pick()") == 2 * len(roots),
           "unexpected caller observation")
    start = source.encode().index(b"emit(p)")
    return source, start, start + len(b"emit(p)")


def tasks():
    counts, rows = Counter(), {}
    for split, cards in brush_callers_cards.cards().items():
        for name, roots, relay, exits, hand in cards:
            _check(_counts(roots, relay, exits) == hand, "brush caller counts: " + name)
            reached, missing = hand if hand is not None else (None, None)
            label = "unknown" if hand is None else "present" if missing else "absent"
            counts[split, label] += 1
            for lang, ext in projection.EXTENSIONS.items():
                source, start, end = render(lang, roots, relay, exits)
                key = "-".join(("callers", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="callers", split=split,
                                 fact="optional_value", options=dict(provider="pick", argument=0, callers="local"),
                                 expected=label, reachedCount=reached, missingCount=missing,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 2), ("absent", 2), ("unknown", 1))},
           "changed caller inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 100,
           "repeated caller example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"] and f["reachedCount"] == c["reachedCount"]
            and f["missingCount"] == c["missingCount"])


trial = site_trial.Trial(script=__file__, dependencies=(brush_callers_cards, projection),
                         models=MODELS, rules=RULES, prefix="site", queue="optional-value",
                         tasks=tasks, witness=witness, root=ROOT, include=lambda row: False)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
