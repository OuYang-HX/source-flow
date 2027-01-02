"""Collisions within one ordered ribbon of three integer key/value pairs."""
from collections import Counter
import json
import operator

from . import ordered_keys_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "ordered_keys"
MODELS = {"keys": 462}
HEADS = {
    "java": ("java", "class Board { static void draw(int x)"),
    "python": ("py", "def draw(x: int):"),
    "go": ("go", "package board\nfunc draw(x int)"),
    "rust": ("rs", "fn draw(x: i32)"),
    "c": ("c", "void draw(int x)"),
    "cpp": ("cpp", "void draw(int x)"),
    "javascript": ("js", "function draw(x)"),
}
HEADS.update({lang: (ext, "function draw(x: number): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext, _ in HEADS.values()}
OPS = {"+": operator.add, "-": operator.sub, "<": operator.lt, "<=": operator.le,
       ">": operator.gt, ">=": operator.ge, "==": operator.eq, "!=": operator.ne}


def _value(term, env):
    def atom(token):
        return int(token) if token.isdecimal() else env[token]

    if " " not in term:
        return atom(term)
    left, op, right = term.split()
    return OPS[op](atom(left), atom(right))


def _colliding_inputs(plan, keys):
    hits = []
    for x in range(-3, 4):
        env = {"x": x}
        if plan:
            initial, guard, replacement = plan
            env["a"] = _value(initial, env)
            if _value(guard, env):
                env["a"] = _value(replacement, env)
        if len({_value(key, env) for key in keys}) < 3:
            hits.append(x)
    return tuple(hits)


def render(lang, plan, keys):
    ext, head = HEADS[lang]
    py = lang == "python"
    end = "" if py or lang == "go" else ";"
    lines = [head if py else head + " {"]
    if plan:
        initial, guard, replacement = plan
        declaration = {"python": "a = ", "go": "a := ", "rust": "let mut a = ",
                       "javascript": "let a = ", "java": "int a = ", "c": "int a = ",
                       "cpp": "int a = "}.get(lang, "let a: number = ")
        lines.append("    " + declaration + initial + end)
        if ext in ("js", "ts", "tsx", "ets"):
            guard = guard.replace(" == ", " === ").replace(" != ", " !== ")
        if lang not in ("python", "go", "rust"):
            guard = "(" + guard + ")"
        lines.append("    if " + guard + (":" if py else " {"))
        lines.append("        a = " + replacement + end)
        if not py:
            lines.append("    }")
    first, second, third = keys
    call = f"ribbon({first}, 1, {second}, 2, {third}, 3)"
    prefix = "\n".join(lines) + "\n    "
    suffix = end + "\n" + ("" if py else "}\n") + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + call + suffix, start, start + len(call.encode())


def tasks():
    rows, counts = {}, Counter()
    for split, cards in ordered_keys_cards.cards().items():
        for name, plan, keys, inputs in cards:
            label = "unknown"
            if inputs is not None:
                _check(inputs == _colliding_inputs(plan, keys), "key collision label: " + name)
                label = "present" if inputs else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, plan, keys)
                key = "-".join(("keys", split, name, lang))
                options = dict(model="integers", domains=[[-3, 3]], arity=6, positions=[0, 2, 4])
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="keys", split=split,
                                 fact="argument_uniqueness", options=options, expected=label,
                                 collisions=len(inputs) if inputs is not None else None,
                                 group="regular" if inputs is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed key inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 200,
           "repeated ribbon example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["reached"] == 7 and f["collisions"] == c["collisions"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(ordered_keys_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="argument-uniqueness", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
