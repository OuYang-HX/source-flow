"""Availability of an integer brush mix at a selected return subexpression."""
import ast
from collections import Counter
import json

from . import reused_mix_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "reused_mix"
MODELS = {"mix": 1041}
HEADS = {
    "java": ("java", "class Board { static int draw(int x, int y)"),
    "python": ("py", "def draw(x: int, y: int) -> int:"),
    "go": ("go", "package board\nfunc draw(x int, y int) int"),
    "rust": ("rs", "fn draw(x: i32, y: i32) -> i32"),
    "c": ("c", "int draw(int x, int y)"),
    "cpp": ("cpp", "int draw(int x, int y)"),
    "javascript": ("js", "function draw(x, y)"),
}
HEADS.update({lang: (ext, "function draw(x: number, y: number): number")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: "binary_operator" if lang == "python" else "binary_expression"
         for lang, (ext, _) in HEADS.items()}


def _term(expr, env):
    def tree(node):
        if isinstance(node, ast.Name):
            return env[node.id]
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return ("literal", node.value)
        op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}[type(node.op)]
        left, right = tree(node.left), tree(node.right)
        if op != "-" and right < left:
            left, right = right, left
        return op, left, right

    return tree(ast.parse(expr, mode="eval").body)


def _paths(steps):
    if not steps:
        yield ()
        return
    first, *tail = steps
    if isinstance(first, str):
        for rest in _paths(tail):
            yield (first, *rest)
    else:
        for arm in first[1:]:
            yield from _paths([*arm, *tail])


def _coverage(steps, selected):
    hits = set()
    for path in _paths(steps):
        env = {key: ("input", key) for key in ("x", "y")}
        for step in path:
            name, value = step.split(" = ")
            env[name] = _term(value, env)
        hits.add(_term(selected, env) in env.values())
    return "partial" if len(hits) == 2 else "all" if True in hits else "none"


def render(lang, steps, companion, selected):
    ext, head = HEADS[lang]
    py = lang == "python"
    ecma = ext in ("js", "ts", "tsx", "ets")
    end = "" if py or lang == "go" else ";"
    lines = [head if py else head + " {"]
    declared = set()

    def block(items, indent):
        for item in items:
            if isinstance(item, tuple):
                test, yes, no = item
                if ecma:
                    test = test.replace(" == ", " === ").replace(" != ", " !== ")
                if lang not in ("go", "rust", "python"):
                    test = "(" + test + ")"
                lines.append(indent + "if " + test + (":" if py else " {"))
                block(yes, indent + "    ")
                if no:
                    lines.append(indent + ("else:" if py else "} else {"))
                    block(no, indent + "    ")
                if not py:
                    lines.append(indent + "}")
                continue
            name, sep, value = item.partition(" = ")
            if sep and name not in declared:
                _check(indent == "    ", "branch-local mix declaration")
                declared.add(name)
                if lang == "go":
                    item = f"{name} := {value}"
                elif lang == "rust":
                    item = "let mut " + item
                elif ecma:
                    annotation = "" if ext == "js" else ": number"
                    item = f"let {name}{annotation} = {value}"
                elif not py:
                    item = "int " + item
            lines.append(indent + item + end)

    block(steps, "    ")
    prefix = "\n".join(lines) + "\n    return " + companion + " + ("
    suffix = ")" + end + "\n" + ("" if py else "}\n") + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    rows, counts = {}, Counter()
    for split, cards in reused_mix_cards.cards().items():
        for name, steps, companion, selected, coverage in cards:
            label = "unknown"
            if coverage is not None:
                _check(coverage == _coverage(steps, selected), "mix coverage: " + name)
                label = "present" if coverage == "all" else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, steps, companion, selected)
                key = "-".join(("mix", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="mix", split=split,
                                 fact="expression_reuse", options=dict(property="available", model="integers"),
                                 expected=label, coverage=coverage,
                                 group="regular" if coverage is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed mix inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 200,
           "repeated mix example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["coverage"] == c["coverage"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(reused_mix_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="expression-reuse", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
