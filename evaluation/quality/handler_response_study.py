"""Structure and path coverage of a drawing handler after entry."""
import ast
from collections import Counter
from itertools import product
import json

from . import handler_response_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "handler_response"
MODELS = {"empty": 1069, "silent": 390}
HEADS = {
    "java": ("java", "class Board { static void paint(boolean day, boolean wide)"),
    "javascript": ("js", "function paint(day, wide)"),
    "cpp": ("cpp", "void paint(bool day, bool wide)"),
    "python": ("py", "def paint(day: bool, wide: bool):"),
}
HEADS.update({lang: (ext, "function paint(day: boolean, wide: boolean): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: "except_clause" if ext == "py" else "catch_clause"
         for ext, _ in HEADS.values()}
PLACEHOLDERS = {"note", "skip", "dot"}


def _truth(node, env):
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _truth(node.operand, env)
    if isinstance(node, ast.BoolOp):
        combine = {ast.And: all, ast.Or: any}[type(node.op)]
        return combine(_truth(part, env) for part in node.values)
    raise ValueError("unexpected brush guard")


def _actions(body, env):
    for step in body:
        if isinstance(step, tuple):
            test, yes, no = step
            branch = yes if _truth(ast.parse(test, mode="eval").body, env) else no
            for action in _actions(branch or (), env):
                yield action
                if action == "return":
                    return
        elif step not in PLACEHOLDERS:
            yield step
            if step == "return":
                return


def _label(model, body):
    traces = [tuple(_actions(body, dict(day=d, wide=w)))
              for d, w in product((False, True), repeat=2)]
    if any(action not in ("mark", "return") for trace in traces for action in trace):
        return None
    if model == "empty":
        return all(step in PLACEHOLDERS for step in body)
    return sum(not trace for trace in traces)


def render(lang, body):
    _, head = HEADS[lang]
    py = lang == "python"
    if py:
        prefix = head + "\n    try:\n        draw()\n    "
        lines = ["except Exception as ex:"]
        placeholders = {"skip": "pass", "dot": "...", "note": "# brush guide"}
    else:
        prefix = head + " {\n    try {\n        draw();\n    } "
        param = {"java": "Exception ex", "cpp": "..."}.get(lang, "ex")
        lines = [f"catch ({param}) {{"]
        placeholders = {"skip": ";", "dot": ";;", "note": "// brush guide"}

    def block(steps, indent):
        if py and not steps:
            lines.append(indent + "pass")
        for step in steps:
            if isinstance(step, str):
                code = step if step == "return" else step + "()"
                lines.append(indent + placeholders.get(step, code + ("" if py else ";")))
                continue
            test, yes, no = step
            if not py:
                test = test.replace(" and ", " && ").replace(" or ", " || ").replace("not ", "!")
                test = "(" + test + ")"
            lines.append(indent + "if " + test + (":" if py else " {"))
            block(yes, indent + "    ")
            if no is not None:
                lines.append(indent + ("else:" if py else "} else {"))
                block(no, indent + "    ")
            if not py:
                lines.append(indent + "}")

    block(body, "        ")
    if not py:
        lines.append("    }")
    selected = "\n".join(lines)
    suffix = "\n" if py else "\n}\n" + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    counts, rows = Counter(), {}
    for (model, split), cards in handler_response_cards.cards().items():
        for name, body, hand in cards:
            result = _label(model, body)
            _check(type(result) is type(hand) and result == hand, "handler label: " + name)
            label = "unknown" if hand is None else "present" if hand else "absent"
            counts[model, split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, body)
                key = "-".join((model, split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model=model, split=split,
                                 fact="handler_response", options=dict(property=model, action="mark"),
                                 expected=label, response=hand,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(model, split, label): n for model in MODELS
                      for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed handler inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 280,
           "repeated handler example")
    return rows


def witness(c, f):
    result = f[c["model"]]
    return (f["site"]["file"] == c["file"]
            and f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and type(result) is type(c["response"]) and result == c["response"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(handler_response_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="handler-response", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
