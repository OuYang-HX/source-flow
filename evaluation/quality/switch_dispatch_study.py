"""Hand-labelled finite dispatch on a drawing palette."""
import ast
from collections import Counter
import json
import operator

from . import site_trial, switch_dispatch_cards
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "switch_dispatch"
MODELS = {"gap": 478, "cross": 484}
PROPERTIES = {"gap": "unhandled", "cross": "crosses"}
HEADS = {
    "java": ("java", "class Board { static int draw(int x)"),
    "javascript": ("js", "function draw(x)"),
    "c": ("c", "int draw(int x)"),
    "cpp": ("cpp", "int draw(int x)"),
    "go": ("go", "package board\nfunc draw(x int) int"),
}
HEADS.update({lang: (ext, "function draw(x: number): number")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
KINDS = {"java": "switch_expression", "go": "expression_switch_statement"}
RULES = {"site-" + ext: KINDS.get(ext, "switch_statement") for ext, _ in HEADS.values()}


def _value(node, x):
    if isinstance(node, ast.Name) and node.id == "x":
        return x
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.BinOp):
        left, right = _value(node.left, x), _value(node.right, x)
        if isinstance(node.op, ast.Mod):
            return (-1 if left < 0 else 1) * (abs(left) % abs(right))
        return {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}[type(node.op)](left, right)
    raise ValueError("unexpected palette selector")


def _continues(actions, x):
    for action in actions:
        if isinstance(action, tuple):
            test, yes, no = action
            name, op, value = test.split()
            _check(name == "x", "unknown test parameter")
            matched = {"<": operator.lt, ">": operator.gt}[op](x, int(value))
            if not _continues(yes if matched else no, x):
                return False
        elif action == "break" or action.startswith("return "):
            return False
        else:
            _check(action.startswith("tone = "), "unknown drawing step")
    return True


def _count(model, selector, arms):
    tree = ast.parse(selector, mode="eval").body
    labels = {label: i for i, (label, _) in enumerate(arms)}
    _check(len(labels) == len(arms), "duplicate palette label")
    total = 0
    for x in range(6):
        index = labels.get(_value(tree, x), labels.get(None))
        if model == "gap":
            total += index is None
        elif index is not None:
            # Adjacent labels enter the same first nonempty body.
            bodies = [actions for _, actions in arms[index:] if actions]
            total += len(bodies) >= 2 and _continues(bodies[0], x)
    return total


def render(lang, selector, arms):
    _, head = HEADS[lang]
    go = lang == "go"
    end = "" if go else ";"
    decl = {"go": "tone := 0", "javascript": "let tone = 0",
            "c": "int tone = 0", "cpp": "int tone = 0", "java": "int tone = 0"}
    prefix = head + " {\n    " + decl.get(lang, "let tone: number = 0") + end + "\n    "
    lines = ["switch " + (selector if go else "(" + selector + ")") + " {"]

    def block(actions, indent):
        for action in actions:
            if isinstance(action, str):
                lines.append(indent + action + end)
            else:
                test, yes, no = action
                lines.append(indent + "if " + (test if go else "(" + test + ")") + " {")
                block(yes, indent + "    ")
                lines.append(indent + "} else {")
                block(no, indent + "    ")
                lines.append(indent + "}")

    for label, actions in arms:
        lines.append("        " + ("default" if label is None else f"case {label}") + ":")
        block(actions, "            ")
    lines.append("    }")
    selected = "\n".join(lines)
    suffix = "\n    return tone" + end + "\n}\n" + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    rows, counts = {}, Counter()
    for (model, split), cards in switch_dispatch_cards.cards().items():
        for name, selector, arms, count in cards:
            label = "unknown"
            if count is not None:
                _check(count == _count(model, selector, arms), "dispatch count: " + name)
                label = "present" if count else "absent"
            counts[model, split, label] += 1
            for lang, (ext, _) in HEADS.items():
                if model == "cross" and lang == "go":
                    continue
                source, start, end = render(lang, selector, arms)
                key = "-".join((model, split, name, lang))
                options = dict(property=PROPERTIES[model], domains=[[0, 5]])
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model=model, split=split,
                                 fact="switch_dispatch", options=options, expected=label, count=count,
                                 group="regular" if count is not None else "protection")
    _check(counts == {(model, split, label): n for model in MODELS
                      for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed dispatch inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 300,
           "repeated dispatch example")
    return rows


def witness(c, f):
    return (f["site"]["file"] == c["file"]
            and f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"] and f[PROPERTIES[c["model"]]] == c["count"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(switch_dispatch_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="switch-dispatch", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
