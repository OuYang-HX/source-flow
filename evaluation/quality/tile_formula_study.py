"""Explicit affine specifications for whole return statements and SQL projections."""
from collections import Counter
import operator

from . import site_trial, tile_formula_cards
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "tile_formula"
MODELS = dict(scale=682)
HEADS = {
    "java": ("java", "class Tile { static int scale(int x)"),
    "python": ("py", "def scale(x: int) -> int:"),
    "javascript": ("js", "function scale(x)"),
    "typescript": ("ts", "function scale(x: number): number"),
    "tsx": ("tsx", "function scale(x: number): number"),
    "arkts": ("ets", "function scale(x: number): number"),
    "go": ("go", "package tile\nfunc scale(x int) int"),
    "rust": ("rs", "fn scale(x: i32) -> i32"),
    "c": ("c", "int scale(int x)"),
    "cpp": ("cpp", "int scale(int x)"),
    "sql": ("sql", "SELECT "),
}
KINDS = {"rust": "return_expression", "sql": "select_expression"}
RULES = {"site-" + ext: KINDS.get(lang, "return_statement") for lang, (ext, _) in HEADS.items()}
FIELDS = ("reached", "mismatches", "minimum", "maximum")
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul}


def evaluate(term, x):
    if term == "x":
        return x
    if type(term) is int:
        return term
    op, left, right = term
    return OPS[op](evaluate(left, x), evaluate(right, x))


def counts(expr):
    rows = [(evaluate(expr, x), 3 * x + 2) for x in range(-12, 16)]
    actual = [value for value, _ in rows]
    return len(rows), sum(value != target for value, target in rows), min(actual), max(actual)


def expression(term, nested=False):
    if not isinstance(term, tuple):
        return str(term)
    if len(term) == 2:
        name, argument = term
        return f"{name}({expression(argument)})"
    op, left, right = term
    text = f"{expression(left, True)} {op} {expression(right, True)}"
    return f"({text})" if nested else text


def render(lang, expr):
    _, head = HEADS[lang]
    value = expression(expr)
    if lang == "sql":
        prefix, selected, suffix = head, value, " FROM palette;"
    elif lang == "python":
        prefix, selected, suffix = head + "\n    ", "return " + value, "\n"
    else:
        prefix = head + " {\n    "
        selected = "return " + value
        suffix = "\n}\n" + ("}\n" if lang == "java" else "")
        if lang == "rust":
            suffix = ";" + suffix
        elif lang != "go":
            selected += ";"
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    groups, rows = Counter(), {}
    for split, name, expr, summary in tile_formula_cards.cards():
        label = "unknown"
        if summary is not None:
            _check(counts(expr) == summary, "different formula statistics for " + name)
            label = "present" if summary[1] else "absent"
        groups[split, label] += 1
        for lang, (ext, _) in HEADS.items():
            source, start, end = render(lang, expr)
            key = "-".join((split, name, lang))
            options = dict(selection="formula", scale=3, offset=2, minParameter=-12, maxParameter=15)
            if lang == "sql":
                options["column"] = "x"
            rows[key] = dict(id=key, file="Tile." + ext, language=lang, source=source,
                             start=start, end=end, model="scale", split=split, fact="guarded_range",
                             options=options, expected=label, summary=summary,
                             group="regular" if summary is not None else "protection")
    _check(groups == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed tile formula inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 220,
           "repeated formula example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and tuple(f[key] for key in FIELDS) == tuple(c["summary"]))


trial = site_trial.Trial(script=__file__, dependencies=(tile_formula_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="guarded-range", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
