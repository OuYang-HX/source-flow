"""Hand-labelled, source-only drawing exercises. The bar marks a fragment boundary."""

_SUFFIX = dict(java="java", python="py", javascript="js", typescript="ts",
               tsx="tsx", arkts="ets", go="go")

# Each row gives night, day and the expected result for the two paths together.
_CALIBRATION = {
    "leader": (
        ("@山|林", "石|@桥", "present"),
        ("@|溪", "@@|泉", "present"),
        ("@日|光", "@月|@影", "absent"),
        ("|@岸", "@|海", "absent"),
        ("@南|门", "北|窗", "unknown"),
        ("@|燕", "@|雀", "unknown"),
    ),
    "quote": (
        ("'蓝'|天", "'白|云", "present"),
        ("青草|地", "红|花'", "present"),
        ("'雪|松'", "墨|^'竹", "absent"),
        ("^'金|沙", "'银^'|河'", "absent"),
        ("寒|星", "暖|'阳'", "unknown"),
        ("'光'|斑", "'霓|虹'", "unknown"),
    ),
    "escape": (
        ("横|线", "竖|线^", "present"),
        ("斜|边^^", "曲|边^^^", "present"),
        ("^圆|环", "方|框^^", "absent"),
        ("粗|^点", "细^|纹", "absent"),
        ("前|景", "背|景^", "unknown"),
        ("中|轴^^", "半径|", "unknown"),
    ),
    "balance": (
        ("[舟|]", "[帆|船", "present"),
        ("湖|[面]", "水]|[波", "present"),
        ("[荷]|叶", "[[莲]|花]", "absent"),
        ("^]|鱼", "'['|[虾]", "absent"),
        ("沙|滩", "贝|壳]", "unknown"),
        ("[彩|石]", "[珊|瑚]", "unknown"),
    ),
}

_HELDOUT = {
    "leader": (
        ("@峰|@顶", "@|@坡", "present"),
        ("|@树", "|枝@叶", "present"),
        ("@|", "|@风@车", "absent"),
        ("@花|瓣", "@藤|蔓@", "absent"),
        ("@雨|伞", "@|@云层", "unknown"),
        ("|@雪峰", "|@冰川", "unknown"),
    ),
    "quote": (
        ("'朝^|霞'", "'夕^|'", "present"),
        ("^^|''", "^|^'雾", "present"),
        ("墨^|'色", "'柳^|'絮'", "absent"),
        ("'初'|'春'", "'深'|^'秋", "absent"),
        ("'薄|荷'", "琥^|'珀", "unknown"),
        ("^|^", "'靛|青", "unknown"),
    ),
    "escape": (
        ("弧^|^", "折^^|^", "present"),
        ("线^|段", "端点^|", "present"),
        ("面^^|积", "棱^^^|^", "absent"),
        ("刻^|度^^", "格^|🟢^^", "absent"),
        ("明^|暗", "深^|^^", "unknown"),
        ("阴^^|影", "投影^^|", "unknown"),
    ),
    "balance": (
        ("[竹^|]]", "[梅^|]", "present"),
        ("'[|]'", "'[|'落][叶", "present"),
        ("^|[草", "[松['|]']柏]", "absent"),
        ("[春|[雨]]", "['雷^|']'电]", "absent"),
        ("^|]鸟", "[雁|群", "unknown"),
        ("[林|间]", "[|']风']", "unknown"),
    ),
}


def _render(language, held, night, day, family):
    prefix = suffix = annotation = ""
    op, term, branch, close = "=", ";", "if (day) {", "}"
    if language == "python":
        header, decl, term, branch, close = "def paint(day):", "", "", "if day:", ""
    elif language == "go":
        prefix = "package canvas\n"
        header, decl, op, term, branch = "func paint(day bool) {", "", ":=", "", "if day {"
    elif language == "java":
        prefix, suffix = "class Panel {\n", "}\n"
        header, decl = "static void paint(boolean day) {", "String "
    else:
        decl = "let "
        header = ("function paint(day) {" if language == "javascript"
                  else "function paint(day: boolean): void {")
        if language in ("tsx", "arkts"):
            annotation = ": string"

    names = ["left", "right"]
    initial = dict(zip(names, night.split("|")))
    updates = dict(zip(names, day.split("|")))
    if held:
        names.reverse()
    lines = [prefix + header]
    for key in names:
        lines.append(f'    {decl}{key}{annotation} {op} "{initial[key]}"{term}')
    lines.append("    " + branch)
    if language == "arkts":
        names.reverse()
    for key in names:
        value = f'"{updates[key]}"'
        if family == "external-left" and key == "left":
            value = f"remote({value})"
        lines.append(f"        {key} = {value}{term}")
    if close:
        lines.append("    " + close)
    arg = "left + right"
    if family in ("local", "external-result"):
        value = f"remote({arg})" if family == "external-result" else arg
        lines.append(f"    {decl}x{annotation} {op} {value}{term}")
        arg = "x"
    lines.append(f"    draw({arg}){term}")
    if close:
        lines.append(close)
    return "\n".join(lines) + "\n" + suffix, arg


def cases() -> list[dict]:
    result = []
    for split, table in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, rows in table.items():
            for language, ext in _SUFFIX.items():
                for index, (night, day, expected) in enumerate(rows):
                    protection = expected == "unknown"
                    families = ("external-result", "external-left") if protection else ("local", "concat")
                    family = families[index % 2]
                    source, arg = _render(language, split == "heldout", night, day, family)
                    start = source.encode().rindex(b"draw(")
                    arg_start = start + len(b"draw(")
                    arg_end = arg_start + len(arg.encode())
                    result.append({
                        "id": f"{split}-{model}-{language}-{index}",
                        "file": f"Panel.{ext}", "language": language, "source": source,
                        "model": model, "split": split, "family": family,
                        "start": start, "end": arg_end + 1, "argStart": arg_start, "argEnd": arg_end,
                        "group": "protection" if protection else "regular",
                        "expected": expected,
                        "matching": None if protection else [1] if expected == "present" else [],
                    })
    return result
