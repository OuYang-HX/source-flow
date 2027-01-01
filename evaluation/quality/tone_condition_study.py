"""Whole drawing conditions over a fixed non-null integer domain."""
from collections import Counter
import json
import operator

from . import site_trial, tone_condition_cards
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "tone_condition"
MODELS = {"always-false": 570, "always-true": 571}
HEADS = {
    "java": ("java", "class Tone { static void draw(int x)"),
    "python": ("py", "def draw(x):"),
    "javascript": ("js", "function draw(x)"),
    "go": ("go", "package tone\nfunc draw(x int)"),
    "rust": ("rs", "fn draw(x: i32)"),
    "c": ("c", "void draw(int x)"),
    "cpp": ("cpp", "void draw(int x)"),
    "sql": ("sql", "SELECT x FROM swatch "),
}
HEADS.update({lang: (ext, "function draw(x: number): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: {"rs": "if_expression", "sql": "where"}.get(ext, "if_statement")
         for ext, _ in HEADS.values()}
COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
           "==": operator.eq, "!=": operator.ne}


def evaluate(term, x):
    op = term[0]
    if op == "not":
        return not evaluate(term[1], x)
    if op == "and":
        return evaluate(term[1], x) and evaluate(term[2], x)
    if op == "or":
        return evaluate(term[1], x) or evaluate(term[2], x)
    return COMPARE[op](x, term[1])


def render(lang, expr):
    tokens = {"python": ("and", "or", "not "), "sql": ("AND", "OR", "NOT ")}
    both, either, negate = tokens.get(lang, ("&&", "||", "!"))

    def predicate(term):
        op = term[0]
        if op == "not":
            return negate + "(" + predicate(term[1]) + ")"
        if op in ("and", "or"):
            word = both if op == "and" else either
            return f"({predicate(term[1])}) {word} ({predicate(term[2])})"
        if op in ("ink", "wash"):
            return op + "(x)"
        if lang == "sql":
            op = {"==": "=", "!=": "<>"}.get(op, op)
        return f"x {op} {term[1]}"

    pred = predicate(expr)
    _, head = HEADS[lang]
    if lang == "sql":
        prefix, selected, suffix = head, "WHERE " + pred, ";"
    elif lang == "python":
        prefix, selected, suffix = head + "\n    ", "if " + pred + ":\n        emit(x)", "\n"
    else:
        if lang not in ("go", "rust"):
            pred = "(" + pred + ")"
        prefix = head + " {\n    "
        selected = "if " + pred + " {\n        emit(x);\n    }"
        suffix = "\n}\n" + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    counts, rows = Counter(), {}
    for (model, split), cards in tone_condition_cards.cards().items():
        for name, expr, yes in cards:
            label = "unknown"
            if yes is not None:
                _check(yes == sum(evaluate(expr, x) for x in range(-12, 16)),
                       "different tone count for " + name)
                target = 0 if model == "always-false" else 28
                label = "present" if yes == target else "absent"
            counts[model, split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, expr)
                key = "-".join((model, split, name, lang))
                options = dict(property=model, minParameter=-12, maxParameter=15)
                if lang == "sql":
                    options["column"] = "x"
                rows[key] = dict(id=key, file="Tone." + ext, language=lang, source=source,
                                 start=start, end=end, model=model, split=split, fact="condition_state",
                                 options=options, expected=label, yes=yes,
                                 group="regular" if yes is not None else "protection")
    _check(counts == {(model, split, label): n for model in MODELS
                      for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed tone inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 440,
           "repeated tone example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["reached"] == 28 and f["trueCount"] == c["yes"]
            and f["falseCount"] == 28 - c["yes"] and f["unknownCount"] == 0)


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(tone_condition_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="condition-state", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
