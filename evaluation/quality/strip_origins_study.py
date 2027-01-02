"""Check strip ownership before a hypothetical difference observation."""
from collections import Counter
import re

from . import site_trial, strip_origins_cards
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "strip_origins"
MODELS = {"origin": 469}
RULES = {"site-c": "call_expression", "site-cpp": "call_expression"}


class _OpaqueTransform(Exception):
    pass


def _reference(left, right, steps):
    """Carry a symbolic strip and an integer offset. Never subtract pointers."""
    def row(bits):
        slots = {"base": ("base", 0), "other": ("other", 0)}

        def location(expr):
            if re.fullmatch(r"(mist|blur|wash|tint)\(\w+\)", expr):
                raise _OpaqueTransform
            address = re.fullmatch(r"&(base|other)\[([0-4])\]", expr)
            if address:
                return address[1], int(address[2])
            term = re.fullmatch(r"(base|other|left|right)(?: ([+-]) ([0-4]))?", expr)
            _check(term and term[1] in slots, "unexpected strip location")
            strip, offset = slots[term[1]]
            if term[2]:
                offset += int(term[3]) if term[2] == "+" else -int(term[3])
            _check(0 <= offset <= 4, "strip offset outside the teaching range")
            return strip, offset

        slots["left"] = location(left)
        slots["right"] = location(right)
        pending = list(steps)
        while pending:
            item = pending.pop(0)
            if isinstance(item, tuple):
                guard, yes, no = item
                _check(guard in ("x0", "x1", "y0", "y1"), "unexpected strip guard")
                flag = (bits >> (1 if guard[0] == "y" else 0)) & 1
                pending[:0] = yes if flag == int(guard[1]) else no
            elif item == "return":
                return "-"
            else:
                name, expr = item.split(" = ")
                _check(name in ("left", "right"), "unexpected strip binding")
                slots[name] = location(expr)
        return "1" if slots["left"][0] != slots["right"][0] else "0"

    try:
        return "".join(row(bits) for bits in range(4))
    except _OpaqueTransform:
        return "?"


def render(left, right, steps):
    lines = ["void draw(int x, int y) {",
             "    int base[4] = {1, 2, 3, 4};",
             "    int other[4] = {1, 2, 3, 4};",
             f"    int *left = {left};", f"    int *right = {right};"]

    def block(items, indent):
        for item in items:
            if isinstance(item, str):
                lines.append(indent + item + ";")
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
    prefix = "\n".join(lines) + "\n    "
    call = "emit(right - left)"
    start = len(prefix.encode())
    return prefix + call + ";\n}\n", start, start + len(call.encode())


def tasks():
    counts, rows = Counter(), {}
    for split, cards in strip_origins_cards.cards().items():
        for name, left, right, steps, trace in cards:
            _check(_reference(left, right, steps) == trace, "strip trace: " + name)
            reached = separate = None
            label = "unknown"
            if trace != "?":
                reached = 4 - trace.count("-")
                separate = trace.count("1")
                _check(reached > 0, "unreachable strip selection")
                label = "present" if separate else "absent"
            source, start, end = render(left, right, steps)
            for lang in ("c", "cpp"):
                counts[split, lang, label] += 1
                key = "-".join(("origin", split, name, lang))
                rows[key] = dict(id=key, file="Board." + lang, language=lang, source=source,
                                 start=start, end=end, model="origin", split=split,
                                 fact="pointer_origin", options=dict(selection="difference", argument=0,
                                                                     inputs="zero"),
                                 expected=label, reachedCount=reached, separateCount=separate,
                                 group="regular" if trace != "?" else "protection")
    _check(counts == {(split, lang, label): n for split in ("calibration", "heldout")
                      for lang in ("c", "cpp")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed strip inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 40,
           "repeated strip example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"] and f["reachedCount"] == c["reachedCount"]
            and f["separateCount"] == c["separateCount"])


trial = site_trial.Trial(script=__file__, dependencies=(strip_origins_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="pointer-origin", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
