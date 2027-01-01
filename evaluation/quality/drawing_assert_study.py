"""Reachable false assertions in five classroom drawing syntaxes."""
from collections import Counter
import operator

from . import drawing_assert_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "drawing_assert"
MODELS = dict(failure=617)
HEADS = {
    "java": ("java", "class Panel { static void draw(int x)"),
    "python": ("py", "def draw(x):"),
    "c": ("c", "void draw(int x)"),
    "cpp": ("cpp", "void draw(int x)"),
    "rust": ("rs", "fn draw(x: i32)"),
}
RULES = {"site-java": "assert_statement", "site-py": "assert_statement",
         "site-c": "call_expression", "site-cpp": "call_expression", "site-rs": "macro_invocation"}
FIELDS = ("reached", "trueCount", "falseCount", "unknownCount")
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "==": operator.eq,
       "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt,
       ">=": operator.ge, "and": operator.and_, "or": operator.or_}


def evaluate(expr, x):
    if expr == "x":
        return x
    if type(expr) is int:
        return expr
    op, left, right = expr
    return OPS[op](evaluate(left, x), evaluate(right, x))


def counts(skip, predicate):
    results = [evaluate(predicate, x) for x in range(-12, 16)
               if skip is None or not evaluate(skip, x)]
    _check(bool(results), "unreachable classroom assertion")
    return (len(results), sum(v is True for v in results), sum(v is False for v in results),
            sum(v is None for v in results))


def render(lang, skip, predicate):
    def term(node):
        if not isinstance(node, tuple):
            return str(node)
        if node == ("shade",):
            return "shade(x)"
        op, left, right = node
        if lang != "python":
            op = {"and": "&&", "or": "||"}.get(op, op)
        return f"({term(left)} {op} {term(right)})"

    _, head = HEADS[lang]
    test = term(predicate)
    if lang == "python":
        prefix = head + "\n    "
        if skip is not None:
            prefix += "if " + term(skip) + ":\n        return\n    "
        selected, suffix = "assert " + test, "\n"
    else:
        prefix = head + " {\n    "
        if skip is not None:
            prefix += "if " + term(skip) + " { return; }\n    "
        if lang == "java":
            selected, suffix = "assert " + test + ";", "\n}\n}\n"
        else:
            selected = ("assert!" if lang == "rust" else "assert") + test
            suffix = ";\n}\n"
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    groups, rows = Counter(), {}
    for split, name, skip, predicate, summary in drawing_assert_cards.cards():
        label = "unknown"
        if summary is not None:
            _check(counts(skip, predicate) == summary, "different assertion counts for " + name)
            label = "present" if summary[2] else "absent"
        groups[split, label] += 1
        for lang, (ext, _) in HEADS.items():
            source, start, end = render(lang, skip, predicate)
            key = "-".join((split, name, lang))
            rows[key] = dict(id=key, file="Panel." + ext, language=lang, source=source,
                             start=start, end=end, model="failure", split=split, fact="condition_state",
                             options=dict(property="can-fail", minParameter=-12, maxParameter=15),
                             expected=label, summary=summary,
                             group="regular" if summary is not None else "protection")
    _check(groups == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed assertion inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 100,
           "repeated drawing assertion")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and tuple(f[key] for key in FIELDS) == tuple(c["summary"]))


trial = site_trial.Trial(script=__file__, dependencies=(drawing_assert_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="condition-state", tasks=tasks,
                         witness=witness, root=ROOT,
                         include=lambda row: row["language"] not in ("java", "python"))
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
