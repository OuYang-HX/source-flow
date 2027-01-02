"""Check explicit pointer assignment before a drawing observation."""
from collections import Counter
from itertools import product

from . import pointer_setup_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "pointer_setup"
MODELS = {"pointer": 824}
RULES = {"site-c": "call_expression", "site-cpp": "call_expression"}


def _reference(steps):
    """Partition surviving input rows, recording whether each has seen a write."""
    def walk(items, rows):
        for item in items:
            if not rows:
                break
            if isinstance(item, tuple):
                guard, yes, no = item
                _check(guard in ("x0", "x1", "y0", "y1"), "unexpected color test")
                column = 0 if guard[0] == "x" else 1
                hit = {r for r in rows if r[column] == int(guard[1])}
                rows = walk(yes, hit) | walk(no, rows - hit)
            elif item == "return":
                return set()
            elif item in ("ink", "blank"):
                rows = {(x, y, True) for x, y, _ in rows}
            else:
                _check(item in ("mist", "blur"), "unexpected color operation")
                raise LookupError
        return rows

    try:
        survivors = walk(steps, {(x, y, False) for x, y in product((0, 1), repeat=2)})
    except LookupError:
        return None
    _check(survivors, "unreachable drawing call")
    return len(survivors), sum(not written for _, _, written in survivors)


def render(lang, steps):
    lines = ["void draw(int x, int y) {", "    int color = 1;", "    int *pad;"]
    text = {"ink": "pad = &color;", "blank": "pad = 0;" if lang == "c" else "pad = nullptr;",
            "return": "return;", "mist": "pad = mist();", "blur": "pad = blur();"}

    def block(items, indent):
        for item in items:
            if isinstance(item, str):
                lines.append(indent + text[item])
                continue
            guard, yes, no = item
            op = "==" if guard[1] == "0" else "!="
            lines.append(indent + f"if ({guard[0]} {op} 0) {{")
            block(yes, indent + "    ")
            if no:
                lines.append(indent + "} else {")
                block(no, indent + "    ")
            lines.append(indent + "}")

    block(steps, "    ")
    source = "\n".join(lines) + "\n    emit(pad);\n}\n"
    start = source.encode().index(b"emit(pad)")
    return source, start, start + len(b"emit(pad)")


def tasks():
    rows, counts = {}, Counter()
    for split, cards in pointer_setup_cards.cards().items():
        for name, steps, hand in cards:
            _check(_reference(steps) == hand, "pointer setup counts: " + name)
            reached, missing = hand if hand is not None else (None, None)
            label = "unknown" if hand is None else "present" if missing else "absent"
            counts[split, label] += 1
            for lang in ("c", "cpp"):
                source, start, end = render(lang, steps)
                key = "-".join(("pointer", split, name, lang))
                rows[key] = dict(id=key, file="Board." + lang, language=lang, source=source,
                                 start=start, end=end, model="pointer", split=split,
                                 fact="definite_assignment",
                                 options=dict(argument=0, inputs="zero", expect="initialized"),
                                 expected=label, reachedCount=reached, missingCount=missing,
                                 group="protection" if hand is None else "regular")
    _check(counts == {(split, label): count for split in ("calibration", "heldout")
                      for label, count in (("present", 3), ("absent", 3), ("unknown", 1))},
           "changed pointer setup balance")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 28,
           "repeated pointer setup example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and f["reachedCount"] == c["reachedCount"] and f["missingCount"] == c["missingCount"])


trial = site_trial.Trial(script=__file__, dependencies=(pointer_setup_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="definite-assignment", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
