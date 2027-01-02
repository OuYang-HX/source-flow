"""Compare an observed drawing condition to a rule on the helper's result."""
import ast
from collections import Counter
import operator

from . import paint_status_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "paint_status"
MODELS = {"status": 253}
OPTIONS = dict(property="differs", basis="return", operator="<", threshold=0,
               helpers="locals", minParameter=-3, maxParameter=3)
HEADS = {
    "java": ("java", "class Board {\nstatic int tone(int x)", "static void draw(int x)", "int code = "),
    "python": ("py", "def tone(x):", "def draw(x):", "code = "),
    "go": ("go", "package board\nfunc tone(x int) int", "func draw(x int)", "code := "),
    "rust": ("rs", "fn tone(x: i32) -> i32", "fn draw(x: i32)", "let code = "),
    "c": ("c", "int tone(int x)", "void draw(int x)", "int code = "),
    "cpp": ("cpp", "int tone(int x)", "void draw(int x)", "int code = "),
    "javascript": ("js", "function tone(x)", "function draw(x)", "const code = "),
}
HEADS.update({lang: (ext, "function tone(x: number): number", "function draw(x: number): void",
                     "const code: number = ")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: "if_expression" if ext == "rs" else "if_statement"
         for ext, *_ in HEADS.values()}


def _value(node, env):
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.BinOp):
        op = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}[type(node.op)]
        return op(_value(node.left, env), _value(node.right, env))
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt,
              ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}[type(node.ops[0])]
        return op(_value(node.left, env), _value(node.comparators[0], env))
    if isinstance(node, ast.BoolOp):
        combine = {ast.And: all, ast.Or: any}[type(node.op)]
        return combine(_value(child, env) for child in node.values)
    raise ValueError("unexpected drawing expression")


def _counts(result, predicate):
    ret = ast.parse(result, mode="eval").body
    pred = ast.parse(predicate, mode="eval").body
    reached = mismatches = 0
    for x in range(-3, 4):
        code = _value(ret, {"x": x})
        reached += 1
        mismatches += _value(pred, {"x": x, "code": code}) != (code < 0)
    return reached, mismatches


def render(lang, result, predicate):
    ext, helper, draw, binding = HEADS[lang]
    if lang == "python":
        prefix = f"{helper}\n    return {result}\n\n{draw}\n    {binding}tone(x)\n    "
        selected = f"if {predicate}:\n        emit(code)"
        suffix = "\n"
    else:
        pred = predicate.replace(" and ", " && ").replace(" or ", " || ")
        if ext in ("js", "ts", "tsx", "ets"):
            pred = pred.replace(" == ", " === ").replace(" != ", " !== ")
        if lang not in ("go", "rust"):
            pred = "(" + pred + ")"
        end = "" if lang == "go" else ";"
        prefix = (f"{helper} {{ return {result}{end} }}\n"
                  f"{draw} {{\n    {binding}tone(x){end}\n    ")
        selected = f"if {pred} {{\n        emit(code){end}\n    }}"
        suffix = "\n}\n" + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    counts, rows = Counter(), {}
    for split, cards in paint_status_cards.cards().items():
        for name, result, pred, reached, mismatches in cards:
            label = "unknown"
            if reached is not None:
                _check(_counts(result, pred) == (reached, mismatches), "status count: " + name)
                label = "present" if mismatches else "absent"
            counts[split, label] += 1
            for lang, (ext, *_) in HEADS.items():
                source, start, end = render(lang, result, pred)
                key = "-".join(("status", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="status", split=split,
                                 fact="condition_state", options=OPTIONS.copy(), expected=label,
                                 reached=reached, mismatches=mismatches,
                                 group="regular" if reached is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed status inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 200,
           "repeated status example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["reached"] == c["reached"] and f["mismatches"] == c["mismatches"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        # The original matrix already records a different Java fact for CWE-253.
        import json
        from .replay import _json
        rows = json.loads(super().layer(scores))
        return _json([dict(row, previous="fact") if row["language"]=="java" else row for row in rows])


trial = Trial(script=__file__, dependencies=(paint_status_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="condition-state", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
