"""Finite entry-to-call reachability of one classroom drawing operation."""
from collections import Counter
import json
import operator

from . import site_trial, tile_arrival_cards
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "tile_arrival"
MODELS = dict(arrival=561)
HEADS = {
    "java": ("java", "class Panel { static void draw(int x)"),
    "python": ("py", "def draw(x: int):"),
    "javascript": ("js", "function draw(x)"),
    "go": ("go", "package panel\nfunc draw(x int)"),
    "rust": ("rs", "fn draw(x: i32)"),
    "c": ("c", "void draw(int x)"),
    "cpp": ("cpp", "void draw(int x)"),
}
HEADS.update({lang: (ext, "function draw(x: number): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext, _ in HEADS.values()}
COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
           "==": operator.eq, "!=": operator.ne}


def evaluate(term, x):
    op = term[0]
    if op == "and":
        return evaluate(term[1], x) and evaluate(term[2], x)
    if op == "or":
        return evaluate(term[1], x) or evaluate(term[2], x)
    return COMPARE[op](x, term[1])


def first_action(steps, x):
    for step in steps:
        if isinstance(step, str):
            return step
        condition, yes, no = step
        action = first_action(yes if evaluate(condition, x) else no, x)
        if action is not None:
            return action
    return None


def render(lang, steps):
    py = lang == "python"
    _, head = HEADS[lang]
    lines = [head if py else head + " {"]

    def condition(term):
        op = term[0]
        if op in ("ink", "wash"):
            return op + "(x)"
        if op in ("and", "or"):
            token = op if py else {"and": "&&", "or": "||"}[op]
            return f"({condition(term[1])}) {token} ({condition(term[2])})"
        return f"x {op} {term[1]}"

    def block(items, indent):
        for item in items:
            if isinstance(item, str):
                stmt = {"emit": "emit(x)", "return": "return"}[item]
                lines.append(indent + stmt + ("" if py or lang == "go" else ";"))
                continue
            guard, yes, no = item
            pred = condition(guard)
            if lang not in ("python", "go", "rust"):
                pred = "(" + pred + ")"
            lines.append(indent + "if " + pred + (":" if py else " {"))
            block(yes, indent + "    ")
            if no:
                lines.append(indent + ("else:" if py else "} else {"))
                block(no, indent + "    ")
            if not py:
                lines.append(indent + "}")

    block(steps, "    ")
    if not py:
        lines.append("}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    _check(source.count("emit(x)") == 1, "expected one drawing call")
    start = source.encode().index(b"emit(x)")
    return source, start, start + len(b"emit(x)")


def tasks():
    counts, rows = Counter(), {}
    for split, name, steps, reached in tile_arrival_cards.cards():
        label = "unknown"
        if reached is not None:
            visits = sum(first_action(steps, x) == "emit" for x in range(-12, 16))
            _check(reached == visits, "different arrival count for " + name)
            label = "present" if reached == 0 else "absent"
        counts[split, label] += 1
        for lang, (ext, _) in HEADS.items():
            source, start, end = render(lang, steps)
            key = "-".join((split, name, lang))
            rows[key] = dict(id=key, file="Panel." + ext, language=lang, source=source,
                             start=start, end=end, model="arrival", split=split, fact="condition_state",
                             options=dict(property="unreachable", minParameter=-12, maxParameter=15),
                             expected=label, reached=reached,
                             group="regular" if reached is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed arrival inventory")
    _check(len(rows) == len({(c["language"], c["source"]) for c in rows.values()}) == 200,
           "repeated arrival example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["reached"] == c["reached"] and f["notReached"] == 28 - c["reached"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(tile_arrival_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="condition-state", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
