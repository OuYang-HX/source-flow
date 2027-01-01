"""Check three simultaneous bounds on a classroom swatch window."""
import ast
from collections import Counter
from copy import deepcopy
from itertools import product
import operator

from . import site_trial, swatch_window_cards
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "swatch_window"
MODELS = {"window": 628}
OPTIONS = dict(domains=[[0, 4], [0, 4]], constraints=[
    dict(arguments=[1, 0, 0], operator=">=", constant=0),
    dict(arguments=[0, 1, 0], operator=">=", constant=0),
    dict(arguments=[1, 1, -1], operator="<=", constant=0),
])
HEADS = {
    "java": ("java", "class Board { static void draw(int x, int y)"),
    "python": ("py", "def draw(x: int, y: int):"),
    "javascript": ("js", "function draw(x, y)"),
    "go": ("go", "package board\nfunc draw(x int, y int)"),
    "rust": ("rs", "fn draw(x: i32, y: i32)"),
    "c": ("c", "void draw(int x, int y)"),
    "cpp": ("cpp", "void draw(int x, int y)"),
}
HEADS.update({lang: (ext, "function draw(x: number, y: number): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext, _ in HEADS.values()}


def _value(node, env):
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.BinOp):
        op = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}[type(node.op)]
        return op(_value(node.left, env), _value(node.right, env))
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op = {ast.Lt: operator.lt, ast.LtE: operator.le,
              ast.Gt: operator.gt, ast.GtE: operator.ge}[type(node.ops[0])]
        return op(_value(node.left, env), _value(node.comparators[0], env))
    raise ValueError("unexpected window expression")


def _counts(guard, args):
    test = ast.parse(guard, mode="eval").body if guard else None
    terms = [ast.parse(arg, mode="eval").body for arg in args]
    reached = violations = 0
    for x, y in product(range(5), repeat=2):
        env = {"x": x, "y": y}
        if test is not None and not _value(test, env):
            continue
        reached += 1
        start, count, extent = (_value(term, env) for term in terms)
        violations += not (0 <= start <= extent and 0 <= count <= extent - start)
    return reached, violations


def render(lang, guard, args):
    py = lang == "python"
    call = "emit(" + ", ".join(args) + ")"
    lines = [HEADS[lang][1] + ("" if py else " {")]
    if guard:
        pred = guard if lang in ("python", "rust", "go") else "(" + guard + ")"
        lines.append("    if " + pred + (":" if py else " {"))
    lines.append(("        " if guard else "    ") + call + ("" if py or lang == "go" else ";"))
    if not py:
        if guard:
            lines.append("    }")
        lines.append("}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode().index(call.encode())
    return source, start, start + len(call.encode())


def tasks():
    counts, rows = Counter(), {}
    for split, cards in swatch_window_cards.cards().items():
        for name, guard, args, reached, violations in cards:
            label = "unknown"
            if reached is not None:
                _check(_counts(guard, args) == (reached, violations), "window counts: " + name)
                label = "present" if violations else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, guard, args)
                key = "-".join(("window", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="window", split=split,
                                 fact="integer_contract", options=deepcopy(OPTIONS), expected=label,
                                 reached=reached, violations=violations,
                                 group="regular" if reached is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed window inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 200,
           "repeated window example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["reached"] == c["reached"] and f["violations"] == c["violations"])


trial = site_trial.Trial(script=__file__, dependencies=(swatch_window_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="integer-contract", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
