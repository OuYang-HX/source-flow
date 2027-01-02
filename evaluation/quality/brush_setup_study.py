"""Check the explicit write requirement at a whole palette handoff."""
from collections import Counter
from itertools import product

from . import brush_setup_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "brush_setup"
MODELS = {"setup": 665}
HEADS = {
    "java": ("java", "class Board { static void draw(int x, int y)", "int pad;"),
    "python": ("py", "def draw(x, y):", ""),
    "javascript": ("js", "function draw(x, y)", "let pad;"),
    "go": ("go", "package board\nfunc draw(x int, y int)", "var pad int"),
    "rust": ("rs", "fn draw(x: i32, y: i32)", "let mut pad: i32;"),
    "c": ("c", "void draw(int x, int y)", "int pad;"),
    "cpp": ("cpp", "void draw(int x, int y)", "int pad;"),
}
HEADS.update({lang: (ext, "function draw(x: number, y: number): void", "let pad: number;")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext, _, _ in HEADS.values()}


def _counts(steps):
    reached = missing = 0
    for x, y in product((0, 1), repeat=2):
        inputs = {"x": x, "y": y}
        written = False
        pending = list(steps)
        while pending:
            step = pending.pop(0)
            if isinstance(step, tuple):
                guard, yes, no = step
                _check(guard in ("x0", "x1", "y0", "y1"), "invalid brush guard")
                pending[:0] = yes if inputs[guard[0]] == int(guard[1]) else no
            elif type(step) is int:
                written = True
            elif step == "return":
                break
            elif step == "emit":
                reached += 1
                missing += not written
                break
            else:
                _check(step in ("mist", "blur"), "unexpected brush step")
                return None
    _check(reached > 0, "unreachable observation")
    return reached, missing


def render(lang, steps):
    ext, head, declaration = HEADS[lang]
    py = lang == "python"
    ecma = ext in ("js", "ts", "tsx", "ets")
    end = "" if py or lang == "go" else ";"
    lines = [head if py else head + " {"]
    if declaration:
        lines.append("    " + declaration)

    def block(items, indent):
        for step in items:
            if isinstance(step, tuple):
                guard, yes, no = step
                op = "==" if guard[1] == "0" else "!="
                if ecma:
                    op += "="
                test = f"{guard[0]} {op} 0"
                if lang not in ("go", "python", "rust"):
                    test = "(" + test + ")"
                lines.append(indent + "if " + test + (":" if py else " {"))
                block(yes, indent + "    ")
                if no:
                    lines.append(indent + ("else:" if py else "} else {"))
                    block(no, indent + "    ")
                if not py:
                    lines.append(indent + "}")
                continue
            if type(step) is int:
                statement = f"pad = {step}"
            elif step in ("mist", "blur"):
                statement = f"pad = {step}(x)"
            else:
                statement = {"return": "return", "emit": "emit(pad)"}[step]
            lines.append(indent + statement + end)

    block(steps, "    ")
    if not py:
        lines.append("}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    target = b"emit(pad)"
    data = source.encode()
    _check(data.count(target) == 1, "expected one palette handoff")
    start = data.index(target)
    return source, start, start + len(target)


def tasks():
    counts, rows = Counter(), {}
    for split, cards in brush_setup_cards.cards().items():
        for name, steps, hand in cards:
            _check(_counts(steps) == hand, "brush setup counts: " + name)
            reached, missing = hand if hand is not None else (None, None)
            label = "unknown" if hand is None else "present" if missing else "absent"
            counts[split, label] += 1
            for lang, (ext, _, _) in HEADS.items():
                source, start, end = render(lang, steps)
                key = "-".join(("setup", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="setup", split=split,
                                 fact="definite_assignment", options=dict(argument=0, inputs="zero", expect="written"),
                                 expected=label, reachedCount=reached, missingCount=missing,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 3), ("absent", 3), ("unknown", 1))},
           "changed brush setup inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 140,
           "repeated brush setup example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and f["reachedCount"] == c["reachedCount"] and f["missingCount"] == c["missingCount"])


trial = site_trial.Trial(script=__file__, dependencies=(brush_setup_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="definite-assignment", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
