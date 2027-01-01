"""Source-only sigil lessons. The row annotations are independent of any analyzer."""

_SUFFIX = dict(java="java", python="py", javascript="js", typescript="ts",
               tsx="tsx", arkts="ets", go="go")

# Night, day, matching rows. A bar separates two literal fragments.
_CALIBRATION = {
    "leading-1": (
        ("~青", "白~", (0,)), ("灰|~", "|~赤", (1,)),
        ("黄~~", "蓝", ()), ("|雪", "雾|~云", ()),
        ("松", "~柏", None), ("~|竹", "梅|~", None),
    ),
    "leading-2": (
        ("~泉", "~~溪", (1,)), ("~|~土", "~~|石", (0, 1)),
        ("~风~", "雨~~", ()), ("|~沙", "~|山", ()),
        ("~岛", "~~湖", None), ("~|~林", "|谷", None),
    ),
    "trailing-1": (
        ("~星", "月~", (1,)), ("日~|", "夜|光", (0,)),
        ("~河", "~~海", ()), ("树|叶", "~|花", ()),
        ("瓦~", "砖", None), ("桥|~", "亭|台", None),
    ),
    "trailing-2": (
        ("马~~", "牛~", (0,)), ("羊~|~", "鹿|~~", (0, 1)),
        ("~~鱼~", "鸟", ()), ("燕|~", "雀~|羽", ()),
        ("舟", "船~~", None), ("帆~|~", "水|浪", None),
    ),
    "interior-1": (
        ("甲~乙", "~丙~", (0,)), ("~~|丁", "戊|~己", (1,)),
        ("~庚~~", "~~~", ()), ("~|辛~", "壬~|~", ()),
        ("子~丑", "寅", None), ("卯|~辰", "巳|~", None),
    ),
    "interior-2": (
        ("一~二", "三~四~五", (1,)), ("六~|~七", "八|九~~", (0,)),
        ("~~十~百~", "千~~", ()), ("万~|亿", "~~|兆~~", ()),
        ("金~~木", "~火", None), ("土~|~水", "木|~", None),
    ),
}

_HELDOUT = {
    "leading-1": (
        ("|晨~", "~|暮", (1,)), ("~|~紫", "|~蓝", (0, 1)),
        ("灯|~", "彩~|带", ()), ("布|~~", "|纹", ()),
        ("|~琴", "棋|~", None), ("书|画", "~|墨", None),
    ),
    "leading-2": (
        ("~|~岸", "|~江", (0,)), ("~舟|~", "|~~~潮", (1,)),
        ("~|梨~", "杏|~~", ()), ("|~桃", "~|李~~", ()),
        ("~|~猫", "狗|~", None), ("|~~虎", "~|兔", None),
    ),
    "trailing-1": (
        ("桂|~", "~荷|花", (0,)), ("柳~|枝", "兰~|", (1,)),
        ("~|菊", "藕~|根", ()), ("~~|茶", "|~果", ()),
        ("笔|~", "砚|台", None), ("纸~|", "印|章", None),
    ),
    "trailing-2": (
        ("波~|", "浪~|~", (1,)), ("云|~~~", "雾~~|", (0, 1)),
        ("峰~|山", "~~岭|~", ()), ("坡~|", "~|崖~", ()),
        ("盘~|~", "碗|~", None), ("茶|杯", "壶|~~", None),
    ),
    "interior-1": (
        ("~|~霜~~", "~冰~|雪~", (1,)), ("春|~~夏", "秋~|~", (0,)),
        ("~~|~~", "~冬|~~", ()), ("东南|~", "~~|西北", ()),
        ("~|城", "街~|巷", None), ("村|~镇", "乡|~", None),
    ),
    "interior-2": (
        ("~山~|河~海~", "水~|田~~", (0,)), ("~~松|竹~~", "兰~|~菊", (1,)),
        ("~梅~|花~", "~~|竹~叶", ()), ("~|~柏~~", "草~|木~~~", ()),
        ("冬~|雪~夜", "~|夏", None), ("晨|~~光", "暮|色", None),
    ),
}


def _render(language, held, night, day, family, reverse):
    pair = "|" in night
    names = ["left", "right"] if pair else ["x"]
    initial = dict(zip(names, night.split("|")))
    updates = dict(zip(names, day.split("|")))
    if held:
        names.reverse()
    helper = family == "helper"
    if family == "external":
        arg = "remote(left, right)" if pair else "remote(x)"
        if held:
            arg = "remote(right + left)" if reverse else "remote(left + right)"
    elif helper:
        arg = "join(left, right)"
    else:
        arg = "left + right" if pair else "x"

    prefix = ""
    suffix = ""
    if language == "python":
        if helper:
            prefix = "def join(a, b): return a + b\n"
        header, decl, op, term, branch, close = "def paint(day):", "", "=", "", "if day:", ""
    elif language == "go":
        prefix = "package palette\n"
        if helper:
            prefix += "func join(a string, b string) string { return a + b }\n"
        header, decl, op, term, branch, close = "func paint(day bool) {", "", ":=", "", "if day {", "}"
    else:
        op, term, branch, close = "=", ";", "if (day) {", "}"
        if language == "java":
            prefix, suffix = "class Panel {\n", "}\n"
            if helper:
                prefix += "static String join(String a, String b) { return a + b; }\n"
            header, decl = "static void paint(boolean day) {", "String "
        else:
            typed = language != "javascript"
            if helper:
                prefix = ("function join(a: string, b: string): string { return a + b; }\n"
                          if typed else "function join(a, b) { return a + b; }\n")
            name = {"typescript": "paint", "tsx": "panel", "arkts": "sketch", "javascript": "paint"}[language]
            header = f"function {name}(day: boolean): void {{" if typed else "function paint(day) {"
            decl = "let "
    lines = [prefix + header]
    lines.extend(f'    {decl}{key} {op} "{initial[key]}"{term}' for key in names)
    lines.append("    " + branch)
    lines.extend(f'        {key} = "{updates[key]}"{term}' for key in names)
    if close:
        lines.append("    " + close)
    lines.append(f"    draw({arg}){term}")
    if close:
        lines.append(close)
    return "\n".join(lines) + "\n" + suffix, arg


def cases() -> list[dict]:
    result = []
    for split, table in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, rows in table.items():
            for language, ext in _SUFFIX.items():
                for index, (night, day, matches) in enumerate(rows):
                    external = matches is None
                    held = split == "heldout"
                    family = ("external" if external else "helper" if held and index % 2 == 0
                              else "concat" if "|" in night else "local")
                    source, arg = _render(language, held, night, day, family, index % 2 == 0)
                    start = source.encode().rindex(b"draw(")
                    arg_start = start + len(b"draw(")
                    arg_end = arg_start + len(arg.encode())
                    result.append({
                        "id": f"{split}-{model}-{language}-{index}",
                        "file": f"Panel.{ext}", "language": language, "source": source,
                        "model": model, "split": split, "family": family,
                        "start": start, "end": arg_end + 1, "argStart": arg_start, "argEnd": arg_end,
                        "group": "protection" if external else "regular",
                        "expected": "unknown" if external else "present" if matches else "absent",
                        "matching": None if external else list(matches),
                    })
    return result
