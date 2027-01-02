"""Freeze whole-call observations of local brush status comparisons."""
from collections import Counter
import json

from . import brush_receipt_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "brush_receipt"
MODELS = {"receipt": 252}
HEADS = {
    "java": ("java", "class Board {\nstatic int tone(int shade)", "static void draw(int x)"),
    "python": ("py", "def tone(shade):", "def draw(x):"),
    "go": ("go", "package board\nfunc tone(shade int) int", "func draw(x int)"),
    "rust": ("rs", "fn tone(shade: i32) -> i32", "fn draw(x: i32)"),
    "c": ("c", "int tone(int shade)", "void draw(int x)"),
    "cpp": ("cpp", "int tone(int shade)", "void draw(int x)"),
    "javascript": ("js", "function tone(shade)", "function draw(x)"),
}
HEADS.update({lang: (ext, "function tone(shade: number): number", "function draw(x: number): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext, _, _ in HEADS.values()}


def _unchecked(steps, copies):
    """Follow both structural continuations until the first comparison or loss."""
    if not copies or not steps or steps[0] == "return":
        return True
    step, *rest = steps
    if isinstance(step, tuple):
        test, yes, no = step
        if test.split()[0] in copies:
            return False
        return any(_unchecked([*arm, *rest], copies) for arm in (yes, no))
    dest, value = step.removeprefix("new ").split(" = ")
    after = copies - {dest}
    if value in copies:
        after.add(dest)
    return _unchecked(rest, after)


def _writes(steps):
    for step in steps:
        if isinstance(step, tuple):
            yield from _writes(step[1])
            yield from _writes(step[2])
        elif " = " in step and not step.startswith("new "):
            yield step.split()[0]


def render(lang, steps):
    ext, helper, draw = HEADS[lang]
    py = lang == "python"
    ecma = ext in ("js", "ts", "tsx", "ets")
    writes = set(_writes(steps))
    end = "" if py or lang == "go" else ";"
    lines = ([helper, "    return shade", "", draw] if py else
             [f"{helper} {{ return shade{end} }}", draw + " {"])

    def declare(name, value):
        if py:
            return f"{name} = {value}"
        if lang == "go":
            return f"{name} := {value}"
        if lang == "rust":
            prefix = "let mut" if name in writes else "let"
        elif ecma:
            prefix = "let" if name in writes else "const"
            if lang != "javascript":
                name += ": number"
        else:
            prefix = "int"
        return f"{prefix} {name} = {value}"

    def block(items, indent):
        for step in items:
            if isinstance(step, str):
                if step.startswith("new "):
                    step = declare(*step[4:].split(" = "))
                lines.append(indent + step + end)
                continue
            test, yes, no = step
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

    block(steps, "    ")
    if not py:
        lines.append("}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    target = b"tone(x)"
    data = source.encode()
    _check(data.count(target) == 1, "expected one brush receipt")
    start = data.index(target)
    return source, start, start + len(target)


def tasks():
    counts, rows = Counter(), {}
    for split, cards in brush_receipt_cards.cards().items():
        for name, expected, steps in cards:
            counts[split, expected] += 1
            if expected != "unknown":
                _check(steps[0] in ("tone(x)", "new code = tone(x)"), "unexpected receipt")
                missed = steps[0] == "tone(x)" or _unchecked(steps[1:], {"code"})
                _check(missed == (expected == "present"), "receipt label: " + name)
            for lang, (ext, _, _) in HEADS.items():
                source, start, end = render(lang, steps)
                key = "-".join(("receipt", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="receipt", split=split,
                                 fact="result_use", options=dict(property="unchecked"),
                                 expected=expected, group="protection" if expected == "unknown" else "regular")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed receipt inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 200,
           "repeated brush receipt")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and bool(f["uncheckedExits"] if c["expected"] == "present" else f["checks"]))


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(brush_receipt_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="result-use", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
