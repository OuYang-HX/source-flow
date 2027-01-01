"""Whole-subscript questions for a four-tile, zero-based drawing contract."""
from collections import Counter
import json
import operator

from . import site_trial, tile_index_cards
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "tile_index"
MODELS = dict(index=129)
HEADS = {
    "java": ("java", "class Panel { static void draw(int x)", "int[] a=new int[]{2,5,6,0}"),
    "python": ("py", "def draw(x):", "a=[2,5,6,0]"),
    "javascript": ("js", "function draw(x)", "let a=[2,5,6,0]"),
    "go": ("go", "package draw\nfunc paint(x int)", "a:=[4]int{2,5,6,0}"),
    "rust": ("rs", "fn draw(x: i32)", "let mut a=[2,5,6,0]"),
    "c": ("c", "void draw(int x)", "int a[4]={2,5,6,0}"),
    "cpp": ("cpp", "void draw(int x)", "int a[4]={2,5,6,0}"),
}
HEADS.update({lang: (ext, "function draw(x: number): void", "let a: number[]=[2,5,6,0]")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
KINDS = dict(java="array_access", python="subscript", go="index_expression", rust="index_expression")
RULES = {"site-" + ext: KINDS.get(lang, "subscript_expression") for lang, (ext, _, _) in HEADS.items()}
FIELDS = ("reached", "below", "above", "minimum", "maximum")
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


def enumerate_indices(condition, index):
    values = [evaluate(index, x) for x in range(-12, 16) if evaluate(condition, x)]
    _check(bool(values), "no admitted input")
    return len(values), sum(v < 0 for v in values), sum(v >= 4 for v in values), min(values), max(values)


def render(lang, condition, index):
    def term(node):
        if not isinstance(node, tuple):
            return str(node)
        if len(node) == 1:
            return node[0] + "(x)"
        op, left, right = node
        if lang != "python":
            op = {"and": "&&", "or": "||"}.get(op, op)
        return f"({term(left)} {op} {term(right)})"

    _, head, array = HEADS[lang]
    pred, offset = term(condition), term(index)
    if lang == "rust":
        offset = f"({offset}) as usize"
    selected = f"a[{offset}]"
    if lang == "python":
        prefix = f"{head}\n    {array}\n    if {pred}:\n        emit("
        suffix = ")\n"
    else:
        prefix = head + " {\n    " + array + ";\n    if " + pred + " {\n        emit("
        suffix = ");\n    }\n}\n" + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    counts, rows = Counter(), {}
    for split, name, condition, index, summary in tile_index_cards.cards():
        label = "unknown"
        if summary is not None:
            _check(summary == enumerate_indices(condition, index), "different index counts for " + name)
            label = "present" if summary[1] or summary[2] else "absent"
        counts[split, label] += 1
        for lang, (ext, _, _) in HEADS.items():
            source, start, end = render(lang, condition, index)
            key = "-".join((split, name, lang))
            rows[key] = dict(id=key, file="Panel." + ext, language=lang, source=source,
                             start=start, end=end, model="index", split=split, fact="guarded_range",
                             options=dict(selection="element", minParameter=-12, maxParameter=15),
                             expected=label, summary=summary,
                             group="regular" if summary is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed tile inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 200,
           "repeated tile example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["extent"] == 4 and tuple(f[key] for key in FIELDS) == tuple(c["summary"]))


class Trial(site_trial.Trial):
    def layer(self,scores):
        return _json([dict(row,previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(tile_index_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="guarded-range", tasks=tasks,
                         witness=witness, root=ROOT, include=lambda row: row["language"] != "java")
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
