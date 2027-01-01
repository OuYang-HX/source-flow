"""Whole division expressions with a bounded integer input, across ten grammars."""
from collections import Counter
import json
import operator

from . import scale_divisor_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "scale_divisor"
MODELS = dict(ratio=369)
HEADS = {
    "java": ("java", "class Scale { static void draw(int x)"),
    "python": ("py", "def draw(x):"),
    "javascript": ("js", "function draw(x)"),
    "go": ("go", "package scale\nfunc draw(x int)"),
    "rust": ("rs", "fn draw(x: i32)"),
    "c": ("c", "void draw(int x)"),
    "cpp": ("cpp", "void draw(int x)"),
}
HEADS.update({lang: (ext, "function draw(x: number): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: "binary_operator" if lang == "python" else "binary_expression"
         for lang, (ext, _) in HEADS.items()}
FIELDS = ("reached", "zero", "minimum", "maximum")
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "<": operator.lt,
       "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq,
       "!=": operator.ne, "and": operator.and_, "or": operator.or_}


def evaluate(term, x):
    if term == "x":
        return x
    if type(term) is int:
        return term
    op, left, right = term
    return OPS[op](evaluate(left, x), evaluate(right, x))


def enumerate_divisors(guard, divisor):
    values = [evaluate(divisor, x) for x in range(-12, 16) if evaluate(guard, x)]
    _check(bool(values), "no admitted scale input")
    return len(values), values.count(0), min(values), max(values)


def render(lang, guard, divisor):
    def term(node):
        if not isinstance(node, tuple):
            return str(node)
        if len(node) == 1:
            return node[0] + "(x)"
        op, left, right = node
        if lang != "python":
            op = {"and": "&&", "or": "||"}.get(op, op)
        return f"({term(left)} {op} {term(right)})"

    _, head = HEADS[lang]
    condition = term(guard)
    denominator = term(divisor)
    if not denominator.startswith("("):
        denominator = "(" + denominator + ")"
    selected = "24 / " + denominator
    if lang == "python":
        prefix = head + "\n    if " + condition + ":\n        emit("
        suffix = ")\n"
    else:
        prefix = head + " {\n    if " + condition + " {\n        emit("
        suffix = ");\n    }\n}\n" + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    counts, rows = Counter(), {}
    for split, name, guard, divisor, summary in scale_divisor_cards.cards():
        label = "unknown"
        if summary is not None:
            _check(summary == enumerate_divisors(guard, divisor), "different divisor counts for " + name)
            label = "present" if summary[1] else "absent"
        counts[split, label] += 1
        for lang, (ext, _) in HEADS.items():
            source, start, end = render(lang, guard, divisor)
            key = "-".join((split, name, lang))
            rows[key] = dict(id=key, file="Scale." + ext, language=lang, source=source,
                             start=start, end=end, model="ratio", split=split, fact="guarded_range",
                             options=dict(selection="divisor", minParameter=-12, maxParameter=15),
                             expected=label, summary=summary,
                             group="regular" if summary is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed scale inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 200,
           "repeated scale example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and tuple(f[key] for key in FIELDS) == tuple(c["summary"]))


class Trial(site_trial.Trial):
    def layer(self,scores):
        return _json([dict(row,previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(scale_divisor_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="guarded-range", tasks=tasks,
                         witness=witness, root=ROOT, include=lambda row: row["language"] != "java")
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
