"""Observe a single boolean read, independently of the final return value."""
import ast
from collections import Counter
from itertools import product
import json

from . import marker_gate_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "marker_gate"
MODELS = {"gate": 768}
HEADS = {
    "java": ("java", "class Board { static boolean draw(boolean enabled, boolean wide, boolean ink)"),
    "python": ("py", "def draw(enabled: bool, wide: bool, ink: bool) -> bool:"),
    "javascript": ("js", "function draw(enabled, wide, ink)"),
    "go": ("go", "package board\nfunc draw(enabled bool, wide bool, ink bool) bool"),
    "rust": ("rs", "fn draw(enabled: bool, wide: bool, ink: bool) -> bool"),
    "c": ("c", "_Bool draw(_Bool enabled, _Bool wide, _Bool ink)"),
    "cpp": ("cpp", "bool draw(bool enabled, bool wide, bool ink)"),
}
HEADS.update({lang: (ext, "function draw(enabled: boolean, wide: boolean, ink: boolean): boolean")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: "identifier" for ext, _ in HEADS.values()}


def _counts(expression):
    tree = ast.parse(expression, mode="eval").body
    reached = different = 0
    for enabled, wide, ink in product((False, True), repeat=3):
        env = dict(enabled=enabled, wide=wide, ink=ink)
        reads = []

        def visit(node):
            if isinstance(node, ast.Name):
                reads.append(node.id)
                return env[node.id]
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                return not visit(node.operand)
            if isinstance(node, ast.BoolOp):
                combine = {ast.And: all, ast.Or: any}[type(node.op)]
                return combine(visit(part) for part in node.values)
            raise ValueError("unexpected marker predicate")

        visit(tree)
        read = "ink" in reads
        reached += read
        different += read != enabled
    return reached, different


def render(lang, expression):
    _, head = HEADS[lang]
    if lang == "python":
        source = head + "\n    return " + expression + "\n"
    else:
        pred = expression.replace(" and ", " && ").replace(" or ", " || ").replace("not ", "!")
        end = "" if lang == "go" else ";"
        source = head + " {\n    return " + pred + end + "\n}\n"
        if lang == "java":
            source += "}\n"
    data = source.encode()
    body = data.index(b"return ")
    _check(data.count(b"ink", body) == 1, "expected a unique ink read")
    start = data.index(b"ink", body)
    return source, start, start + len(b"ink")


def tasks():
    counts, rows = Counter(), {}
    for split, cards in marker_gate_cards.cards().items():
        for name, expr, reached, different in cards:
            label = "unknown"
            if reached is not None:
                _check(_counts(expr) == (reached, different), "marker counts: " + name)
                label = "present" if different else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, expr)
                key = "-".join(("gate", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="gate", split=split,
                                 fact="evaluation_gate", options=dict(inputs="parameters", expected=["input", 0]),
                                 expected=label, reached=reached, different=different,
                                 group="regular" if reached is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed marker inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 200,
           "repeated marker example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["reached"] == c["reached"] and f["different"] == c["different"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(marker_gate_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="evaluation-gate", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
