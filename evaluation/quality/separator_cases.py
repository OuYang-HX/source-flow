"""Hand-labelled drawing data. No parser or analyzer contributes to the answers."""

_SUFFIX = dict(java="java", python="py", javascript="js", typescript="ts",
               tsx="tsx", arkts="ets", go="go")
_TOKENS = dict(argument=",", value="=", record="||", line="¶", section="##", expression="+")

# Night, day, day match. None marks malformed drawing data.
_CALIBRATION = {
    "argument": (
        ("暮蓝", "天青,细毫", True),
        ("'紫,灰'", "'藤黄,赭石',软锋,淡", True),
        ("墨^,黑", "'海蓝,青绿'", False),
        ("深棕", "朱红^,橘", False),
        ("灰蓝", "'霜白,银", None),
        ("紫", "粉,圆头^", None),
    ),
    "value": (
        ("线宽", "线宽=二", True),
        ("色阶", "笔^=尖=硬", True),
        ("'墨量=少'", "注'浓度=高'", False),
        ("边框", "粗细^=中", False),
        ("透明度", "亮度='暗", None),
        ("纸色", "底色^", None),
    ),
    "record": (
        ("孤舟", "渡口||帆影", True),
        ("雨|点", "云^|||塔", True),
        ("'松林'", "'石桥||流水'", False),
        ("远山", "炊烟|^|村庄", False),
        ("天际", "'雁群||落日", None),
        ("小径", "竹篱||花圃^", None),
    ),
    "line": (
        ("夜题", "春江¶水暖", True),
        ("尾注", "'山¶川'¶图例", True),
        ("落款", "'题^'字¶甲'", False),
        ("侧记", "其一^¶其二", False),
        ("引文", "上联¶'下联", None),
        ("短句", "题签^", None),
    ),
    "section": (
        ("背景", "底纸##铅稿", True),
        ("#暗部", "阴影###高光", True),
        ("平涂", "'明面##背面'", False),
        ("底纹", "轮廓^##细节", False),
        ("前景", "'近景##中景", None),
        ("天空", "云层##光晕^", None),
    ),
    "expression": (
        ("月牙", "圆弧+半径", True),
        ("斜纹", "横线^^+竖线", True),
        ("星形", "'花瓣+花心'", False),
        ("曲线", "波峰^+波谷^+基线", False),
        ("方格", "矩形+'对角线", None),
        ("椭圆", "长轴^", None),
    ),
}

# Each pair supplies the left and right parts of the same field.
_HELDOUT = {
    "argument": (
        (("墨", "绿"), ("'薄荷", ",绿',短锋"), True),
        (("松^", ",烟"), ("胭脂^", "^,长毫"), True),
        (("银", "灰"), ("'珊瑚^", "',粉'"), False),
        (("靛", "青"), ("湖蓝^", ",浅"), False),
        (("茶", "褐"), ("'石", "青,湿"), None),
        (("米", "黄"), ("金,", "扁头^"), None),
    ),
    "value": (
        (("柔", "度"), ("湿度", "=低"), True),
        (("笔", "触"), ("'笔=", "端'=圆"), True),
        (("字", "距"), ("'间隔", "=宽'"), False),
        (("图", "样"), ("纹理^", "=麻"), False),
        (("颜", "料"), ("饱和度=", "'高"), None),
        (("画", "幅"), ("比例", "尺^"), None),
    ),
    "record": (
        (("江", "岸"), ("礁石|", "|浪花"), True),
        (("水", "鸟"), ("渔网^|", "||浮标"), True),
        (("池", "塘"), ("'荷叶|", "|蜻蜓'"), False),
        (("柳", "堤"), ("石阶^", "||亭台"), False),
        (("草", "坡"), ("'牧场|", "|羊群"), None),
        (("沙", "滩"), ("贝壳|", "|脚印^"), None),
    ),
    "line": (
        (("诗", "题"), ("白日¶", "依山尽"), True),
        (("副", "题"), ("序^", "🌙¶正文"), True),
        (("跋", "文"), ("'甲^'", "¶乙'"), False),
        (("旁", "批"), ("卷首^", "¶卷尾"), False),
        (("章", "名"), ("页眉¶", "'页脚"), None),
        (("花", "签"), ("小", "楷^"), None),
    ),
    "section": (
        (("画", "布"), ("底稿#", "#水彩"), True),
        (("暗", "纹"), ("'墨##", "线'##罩色"), True),
        (("远", "景"), ("'山#", "#雾'"), False),
        (("蒙", "版"), ("反光#^", "#倒影"), False),
        (("纸", "纹"), ("'素描", "##设色"), None),
        (("光", "斑"), ("柔光#", "#叠色^"), None),
    ),
    "expression": (
        (("轮", "轴"), ("中心", "+偏移"), True),
        (("外", "圈"), ("内径^", "+厚度+边距"), True),
        (("角", "点"), ("'顶点+", "向量'"), False),
        (("切", "线"), ("弧长^", "+余量"), False),
        (("椭", "球"), ("'球面+", "投影"), None),
        (("网", "格"), ("步长+", "间隙^"), None),
    ),
}


def _render(language, night, day):
    names = ("x",) if isinstance(night, str) else ("left", "right")
    if names == ("x",):
        night, day = (night,), (day,)
    prefix = suffix = ""
    if language == "python":
        header, decl, op, term, branch, close = "def paint(day):", "", "=", "", "if day:", ""
    elif language == "go":
        prefix = "package palette\n"
        header, decl, op, term, branch, close = "func paint(day bool) {", "", ":=", "", "if day {", "}"
    else:
        op, term, branch, close = "=", ";", "if (day) {", "}"
        if language == "java":
            prefix, suffix = "class Panel {\n", "}\n"
            header, decl = "static void paint(boolean day) {", "String "
        else:
            decl = "let "
            name = {"typescript": "paint", "tsx": "panel", "arkts": "sketch"}.get(language)
            header = f"function {name}(day: boolean): void {{" if name else "function paint(day) {"
    lines = [prefix + header]
    lines.extend(f'    {decl}{key} {op} "{value}"{term}' for key, value in zip(names, night))
    lines.append("    " + branch)
    lines.extend(f'        {key} = "{value}"{term}' for key, value in zip(names, day))
    if close:
        lines.append("    " + close)
    if len(names) == 2:
        lines.append(f"    {decl}x {op} left + right{term}")
    lines.append(f"    draw(x){term}")
    if close:
        lines.append(close)
    return "\n".join(lines) + "\n" + suffix


def cases() -> list[dict]:
    result = []
    for split, table in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, rows in table.items():
            for language, ext in _SUFFIX.items():
                for index, (night, day, match) in enumerate(rows):
                    source = _render(language, night, day)
                    start = source.encode().rindex(b"draw(x)")
                    result.append({
                        "id": f"{split}-{model}-{language}-{index}",
                        "file": f"Panel.{ext}", "language": language, "source": source,
                        "model": model, "token": _TOKENS[model], "split": split,
                        "family": "local" if split == "calibration" else "concat",
                        "start": start, "end": start + len(b"draw(x)"),
                        "argStart": start + len(b"draw("), "argEnd": start + len(b"draw(x"),
                        "group": "protection" if match is None else "regular",
                        "expected": "unknown" if match is None else "present" if match else "absent",
                        "matching": None if match is None else [1] if match else [],
                    })
    return result
