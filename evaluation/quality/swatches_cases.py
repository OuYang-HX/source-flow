"""Hand-labelled drawing exercises. No examples are executed."""
import hashlib
import json

_EXT = dict(java="java", python="py", javascript="js", typescript="ts", tsx="tsx", arkts="ets")
_LABELS = ("oldValues", "newValues", "expected")


def _branch(test, yes, no=()):
    return test, yes, no


def _exercises():
    # Row codes are transcribed independently of the rendering logic.
    c, h = "calibration", "heldout"
    r, b, w = 'tone = "red"', 'tone = "blue"', 'tone = "white"'
    stop = ('return "skip"',)
    fork = _branch("warm", (r,), (b,))
    mix = 'tone = warm ? "red" : "blue"'
    yield c, "wash", 1, (r,), (b,), "rr", "bb"
    yield c, "wheel", 1, (mix,), ('tone = warm ? "blue" : "red"',), "br", "rb"
    yield c, "paper", 2, (_branch("soft", stop), mix), (_branch("!soft", stop), mix), "br--", "--br"
    yield c, "corner", 2, (r, _branch("warm && soft", (w,))), (
        r, _branch("warm && soft", (b,))), "rrrw", "rrrb"
    yield c, "edge", 2, (mix, _branch("soft", ('tone = tone + "+"',))), (
        mix, _branch("soft", ('tone = "+" + tone',))), [
        "blue","red","blue+","red+"], ["blue","red","+blue","+red"]
    yield c, "base", 1, ('tone = "bl" + "ue"',), (b,), "bb", "bb"
    yield c, "brush", 1, (mix,), (w, fork), "br", "br"
    yield c, "layer", 2, (mix, w), ('tone = soft ? "red" : "blue"', w), "wwww", "wwww"
    yield c, "mask", 2, (_branch("warm || soft", stop), r), (
        _branch("warm", stop), _branch("soft", stop), r), "r---", "r---"
    yield c, "drop", 2, ('ink = "水"', 'tone = ink + "色"'), ('tone = "水色"',), ["水色"]*4, ["水色"]*4

    yield h, "grain", 3, (w, _branch("dry", (fork,))), (
        w, _branch("dry", (_branch("warm || soft", (r,), (b,)),))), "wwwwbrbr", "wwwwbrrr"
    yield h, "frame", 2, (mix, _branch("soft && warm", stop)), (
        mix, _branch("soft || warm", stop)), "brb-", "b---"
    yield h, "stencil", 2, (mix, 'ink = tone', b, 'tone = ink'), (
        mix, b, 'ink = tone', 'tone = ink'), "brbr", "bbbb"
    yield h, "glaze", 3, (_branch("!dry", stop), 'tone = warm && soft ? "red" : "blue"'), (
        _branch("!dry", stop), 'tone = warm && soft ? "blue" : "red"'), "----bbbr", "----rrrb"
    yield h, "line", 1, ('tone = ""', _branch("warm", ('tone = tone + "墨"',))), (
        'tone = " "', _branch("warm", ('tone = tone + "墨"',))), ["","墨"], [" "," 墨"]
    yield h, "shade", 3, ('tone = warm && (soft || dry) ? "red" : "blue"',), (
        b, _branch("warm", (_branch("soft || dry", (r,)),))), "bbbrbrbr", "bbbrbrbr"
    yield h, "palette", 1, (mix, 'ink = tone', 'tone = ink + ink'), (
        'tone = warm ? "redred" : "blueblue"',), ["blueblue","redred"], ["blueblue","redred"]
    yield h, "blend", 2, (mix, 'ink = soft ? "s" : "h"', 'tone = tone + ink'), (
        'ink = soft ? "s" : "h"', mix, 'tone = tone + ink'), [
        "blueh","redh","blues","reds"], ["blueh","redh","blues","reds"]
    yield h, "rim", 2, (w, _branch("warm", (r,), (_branch("soft", stop),))), (
        _branch("!warm && soft", stop), 'tone = warm ? "red" : "white"'), "wr-r", "wr-r"
    yield h, "chalk", 3, (_branch("dry && !soft", stop), mix, _branch("dry && !soft", (w,))), (
        mix, _branch("!soft && dry", stop)), "brbr--br", "brbr--br"

    yield c, "border", 1, (r,), ('tone = pickInk()',), None, None
    yield c, "panel", 1, (mix,), ('tone = soft ? "red" : "blue"',), None, None
    yield h, "sketch", 2, (mix, _branch("soft", ('tone = pickInk()',))), (mix,), None, None
    yield h, "canvas", 3, ('tone = dry ? "red" : "blue"',), (mix,), None, None


def _render(lang, arity, statements):
    py = lang == "python"
    java = lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    args = ", ".join(("boolean " if java else "") + name + (": boolean" if typed else "")
                     for name in ("warm", "soft", "dry")[:arity])
    if java:
        lines = ["class Swatch {", f"    static String paint({args}) {{"]
    elif py:
        lines = [f"def paint({args}):"]
    else:
        lines = [f"function paint({args})" + (": string" if typed else "") + " {"]
    declared = set()

    def condition(s):
        if py:
            return s.replace("!", "not ").replace(" && ", " and ").replace(" || ", " or ")
        return "(" + s + ")"

    def write(block, depth):
        pad = "    " * depth
        for stmt in block:
            if isinstance(stmt, tuple):
                test, yes, no = stmt
                lines.append(pad + "if " + condition(test) + (":" if py else " {"))
                write(yes, depth + 1)
                if no:
                    lines.append(pad + ("else:" if py else "} else {"))
                    write(no, depth + 1)
                if not py:
                    lines.append(pad + "}")
                continue
            if " = " in stmt:
                name, expr = stmt.split(" = ")
                if py and " ? " in expr:
                    test, pair = expr.split(" ? ")
                    yes, no = pair.split(" : ")
                    expr = f"{yes} if {condition(test)} else {no}"
                lhs = name
                if not py and name not in declared:
                    lhs = ("String " if java else "let ") + name + (": string" if typed else "")
                    declared.add(name)
                stmt = lhs + " = " + expr
            lines.append(pad + stmt + ("" if py else ";"))

    write((*statements, "return tone"), 2 if java else 1)
    if java:
        lines.append("    }")
    if not py:
        lines.append("}")
    source = "\n".join(lines) + "\n"
    start = source.encode("utf-8").rindex(b"tone")
    return dict(source=source, start=start, end=start + 4)


def _values(table):
    if table is None:
        return None
    if isinstance(table, list):
        return table.copy()
    codes = {"r": "red", "b": "blue", "w": "white", "-": None}
    return [codes[key] for key in table]


def cases():
    rows = []
    for split, family, n, before, after, old, new in _exercises():
        m = {"panel": 2, "canvas": 1}.get(family, n)
        for lang, ext in _EXT.items():
            rows.append(dict(
                id=f"{family}-{lang}", family=family, language=lang, file=f"Swatch.{ext}",
                model="text-delta", inputs=n, split=split,
                group="protection" if old is None else "regular",
                before=_render(lang, n, before), after=_render(lang, m, after),
                oldValues=_values(old), newValues=_values(new),
                expected="unknown" if old is None else "equal" if old == new else "changed",
            ))
    return sorted(rows, key=lambda row: row["id"])


def registration():
    def digest(rows):
        payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256((payload + "\n").encode("utf-8")).hexdigest()

    rows = cases()
    return dict(
        cases=digest(rows),
        inputs=digest([{k: v for k, v in row.items() if k not in _LABELS} for row in rows]),
        labels=digest([{k: row[k] for k in ("id", *_LABELS)} for row in rows]),
    )
