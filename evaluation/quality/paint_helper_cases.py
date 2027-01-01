"""Hand-labeled source lessons on the text passed to tint."""

_EXT = dict(java="java", python="py", javascript="js", typescript="ts",
            tsx="tsx", arkts="ets", go="go")

# A helper lists its name, local bindings in source order, and return expression.
_JOIN = ("joinInk", (("mix", "a + b"),), "mix")
_FIRST = ("baseInk", (("base", "a"),), "base")
_LAST = ("topInk", (("top", "b"), ("copy", "top")), "copy")
_SWAP = ("reverseInk", (("left", "b"), ("right", "a"), ("pair", "left + right")), "pair")

# Family, night, day, helpers, expression, bind before tint, label, night/day observations.
_CALIBRATION = [
    ("append", "蓝", "青", [_JOIN], 'joinInk(x, "墨")', False,
     "changes", ["蓝墨", "青墨"]),
    ("reverse", "紫", "白", [_SWAP], 'reverseInk(x, "淡")', True,
     "changes", ["淡紫", "淡白"]),
    ("ignore-last", "山", "海", [_FIRST], 'baseInk("金", x)', False,
     "stable", ["金", "金"]),
    ("ignore-first", "松", "柏", [_LAST], 'topInk(x, "绿")', True,
     "stable", ["绿", "绿"]),
    ("night-only", "星", "日", [_JOIN], 'joinInk("绘", x)', True,
     "reach-only", ["绘星", None]),
    ("missing-local", "灰", "银",
     [("shade", (("tone", "glaze(a)"),), "tone + b")], 'shade(x, "粉")', False,
     "unknown", None),
    ("missing-return", "荷", "兰",
     [("petal", (("bud", "a + b"),), "bloom(bud)")], 'petal(x, "花")', True,
     "unknown", None),
    ("rewrite", "朱", "赤",
     [("wash", (("hue", "a"), ("hue", "hue + b")), "hue")], 'wash(x, "砂")', False,
     "unknown", None),
]

_HELDOUT = [
    ("repeat", "云", "霞",
     [("echoInk", (("line", "a + b"), ("mark", "line + a")), "mark")],
     'echoInk(x, "映")', True, "changes", ["云映云", "霞映霞"]),
    ("forward", "雪", "雨",
     [_SWAP, ("frame", (("tile", "reverseInk(b, a)"),), 'tile + "图"')],
     'frame(x, "景")', False, "changes", ["雪景图", "雨景图"]),
    ("drop-inner", "柳", "梅", [_JOIN, _LAST], 'topInk(joinInk(x, "枝"), "纸")', False,
     "stable", ["纸", "纸"]),
    ("drop-forwarded", "峰", "谷",
     [_FIRST, ("seal", (("word", "baseInk(b, a)"), ("stamp", 'word + "印"')), "stamp")],
     'seal(x, "石")', True, "stable", ["石印", "石印"]),
    ("day-only", "月", "阳", [_LAST], 'topInk("光", x)', False,
     "reach-only", [None, "阳"]),
    ("missing-inner", "木", "竹", [_JOIN], 'joinInk(grain(x), "纹")', True,
     "unknown", None),
    ("missing-chain", "池", "湖",
     [_JOIN, ("scene", (("view", "joinInk(a, b)"), ("sky", "reflect(view)")), "sky")],
     'scene(x, "水")', False, "unknown", None),
    ("rewrite-copy", "霜", "露",
     [("veil", (("fog", "b"), ("mist", "fog + a"), ("fog", "mist")), "fog")],
     'veil(x, "薄")', True, "unknown", None),
]


def _render(language, family, night, day, helpers, expr, bind):
    py, go, java = language == "python", language == "go", language == "java"
    term = "" if py or go else ";"
    close = [] if py else ["}"]
    lines = ["package palette"] if go else ["class Panel {"] if java else []

    def header(name, entry=False):
        if py:
            return f"def {name}(" + ("day):" if entry else "a, b):")
        if go:
            return f"func {name}(" + ("day bool) {" if entry else "a string, b string) string {")
        if java:
            return (f"static void {name}(boolean day) {{" if entry else
                    f"static String {name}(String a, String b) {{")
        if language == "javascript":
            return f"function {name}(" + ("day) {" if entry else "a, b) {")
        return f"function {name}(" + ("day: boolean): void {" if entry else
                                     "a: string, b: string): string {")

    def declare(key, value):
        prefix = "" if py or go else "String " if java else "let "
        op = ":=" if go else "="
        return f"    {prefix}{key} {op} {value}{term}"

    for name, bindings, result in helpers:
        lines.append(header(name))
        seen = set()
        for key, value in bindings:
            lines.append(f"    {key} = {value}{term}" if key in seen else declare(key, value))
            seen.add(key)
        lines.extend([f"    return {result}{term}", *close])

    entry = {"tsx": "panel", "arkts": "sketch"}.get(language, "paint")
    lines.extend([header(entry, True), declare("x", f'"{night}"')])
    lines.append("    if day:" if py else "    if day {" if go else "    if (day) {")
    lines.append(f'        x = "{day}"{term}')
    if family == "night-only":
        lines.append(f"        return{term}")
    if family == "day-only":
        lines.extend(["    else:" if py else "    } else {", f"        return{term}"])
    if not py:
        lines.append("    }")
    if bind:
        lines.append(declare("ink", expr))
    arg = "ink" if bind else expr
    lines.extend([f"    tint({arg}){term}", *close])
    if java:
        lines.append("}")
    return "\n".join(lines) + "\n", arg


def cases() -> list[dict]:
    rows = []
    for split, bank in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for language, ext in _EXT.items():
            for family, night, day, helpers, expr, bind, expected, outcomes in bank:
                source, arg = _render(language, family, night, day, helpers, expr, bind)
                start = source.encode().rindex(b"tint(")
                arg_start = start + len(b"tint(")
                arg_end = arg_start + len(arg.encode())
                rows.append({
                    "id": f"{split}-{language}-{family}", "language": language,
                    "file": f"Panel.{ext}", "source": source, "split": split, "family": family,
                    "start": start, "end": arg_end + 1, "argStart": arg_start, "argEnd": arg_end,
                    "expected": expected, "outcomes": None if outcomes is None else list(outcomes),
                })
    return rows
