"""Structural lifetime of the initial local brush assignment."""
from collections import Counter
import json

from . import site_trial, stroke_lifetime_cards
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "stroke_lifetime"
MODELS = {"lifetime": 563}
HEADS = {
    "java": ("java", "class Board { static int draw(int x)"),
    "python": ("py", "def draw(x: int) -> int:"),
    "go": ("go", "package board\nfunc draw(x int) int"),
    "rust": ("rs", "fn draw(x: i32) -> i32"),
    "c": ("c", "int draw(int x)"),
    "cpp": ("cpp", "int draw(int x)"),
    "javascript": ("js", "function draw(x)"),
}
HEADS.update({lang: (ext, "function draw(x: number): number")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: "identifier" for ext, _ in HEADS.values()}


def _paths(steps):
    """Expand ordinary arms into straight paths, stopping at each return."""
    if not steps:
        yield ()
        return
    first, *rest = steps
    if isinstance(first, tuple):
        test, yes, no = first
        for arm in (yes, no):
            for suffix in _paths([*arm, *rest]):
                yield (test, *suffix)
    elif first.startswith("return "):
        yield (first,)
    else:
        for suffix in _paths(rest):
            yield (first, *suffix)


def _read(path):
    for step in path:
        lhs, sep, expr = step.partition(" = ")
        if "brush" in (expr if sep else step).split():
            return True
        if sep and lhs == "brush":
            return False
    return False


def _writes(steps):
    for step in steps:
        if isinstance(step, tuple):
            if _writes(step[1]) or _writes(step[2]):
                return True
        elif step.startswith("brush = "):
            return True
    return False


def render(lang, initial, steps):
    ext, head = HEADS[lang]
    py = lang == "python"
    ecma = ext in ("js", "ts", "tsx", "ets")
    end = "" if py or lang == "go" else ";"
    prefix = head + ("\n    " if py else " {\n    ")
    if lang == "rust":
        prefix += "let mut " if _writes(steps) else "let "
    elif ecma:
        prefix += "let " if _writes(steps) else "const "
    elif lang in ("java", "c", "cpp"):
        prefix += "int "
    annotation = ": number" if ext in ("ts", "tsx", "ets") else ""
    assign = " := " if lang == "go" else " = "
    lines = [prefix + "brush" + annotation + assign + initial + end]

    def block(items, indent):
        for step in items:
            if isinstance(step, str):
                lines.append(indent + step + end)
                continue
            cond, yes, no = step
            keyword = "if"
            if cond.startswith("while "):
                keyword = "for" if lang == "go" else "while"
                cond = cond[6:]
            if ecma:
                cond = cond.replace(" == ", " === ").replace(" != ", " !== ")
            if lang not in ("python", "go", "rust"):
                cond = "(" + cond + ")"
            lines.append(indent + keyword + " " + cond + (":" if py else " {"))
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
    start = len(prefix.encode())
    return source, start, start + len(b"brush")


def tasks():
    counts, rows = Counter(), {}
    for split, cards in stroke_lifetime_cards.cards().items():
        for name, initial, steps, usage in cards:
            label = "unknown"
            if usage is not None:
                outcomes = {_read(path) for path in _paths(steps)}
                observed = "may" if len(outcomes) == 2 else "must" if True in outcomes else "never"
                _check(usage == observed, "brush lifetime label: " + name)
                label = "present" if usage == "never" else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, initial, steps)
                _check(source.encode()[start:end] == b"brush", "wrong brush site")
                key = "-".join(("lifetime", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="lifetime", split=split,
                                 fact="definition_use", options=dict(property="unused"),
                                 expected=label, usage=usage,
                                 group="regular" if usage is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed lifetime inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 200,
           "repeated brush lifetime example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["usage"] == c["usage"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(stroke_lifetime_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="definition-use", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
