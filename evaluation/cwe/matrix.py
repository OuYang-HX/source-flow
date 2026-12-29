"""The reviewer's view of the classroom evidence, independent of CWE ancestry."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from pathlib import Path

from jstring.languages import LANGUAGES

# Keys use Source Flow's canonical language order. The values are the actual
# ast-grep output labels, including our two explicitly registered grammars.
GRAMMARS = {
    "java": "Java", "javascript": "JavaScript", "typescript": "TypeScript", "tsx": "Tsx",
    "arkts": "arkts", "python": "Python", "go": "Go", "c": "C", "cpp": "Cpp",
    "rust": "Rust", "sql": "sql",
}
_NAMES = {"C++": "Cpp", "SQL": "sql"}
# Our own exercise titles, never a copy of the official weakness descriptions.
EXERCISES = {
    129: "小数组与形参下标", 190: "定宽数值加一", 191: "定宽数值减一",
    193: "零起计数的末端边界", 197: "显式数值窄化", 252: "忽略数学函数返回值",
    369: "除数表达式", 390: "检测异常或错误后未采取动作", 395: "用空指针异常作分支",
    396: "宽泛捕获异常", 397: "声明或抛出宽泛异常", 462: "键值对列表中的重复键",
    476: "可能为空的坐标或标签访问",
    478: "多分支缺少默认项", 481: "布尔上下文中的赋值", 482: "独立语句中的比较",
    483: "只有第一条语句受条件控制", 484: "相邻分支隐式贯穿", 486: "用类名判断类型",
    491: "可覆盖的克隆方法", 500: "公开的可写静态成员", 546: "显式维护标记",
    561: "无法选中的分支或语句", 563: "局部赋值被覆盖", 568: "终结器未调用父实现",
    570: "恒假条件", 571: "恒真条件", 572: "直接调用线程的 run 方法",
    580: "克隆时直接创建对象", 581: "只声明相等方法", 582: "公开共享的数组",
    583: "公开的终结器", 584: "从 finally 返回", 585: "空同步块",
    586: "在终结器外直接调用终结方法", 595: "对象身份与内容比较", 597: "字符串比较语义",
    607: "公开的可变对象引用", 674: "无条件直接自调用", 768: "短路右侧的局部写入",
    783: "容易混淆的运算优先级", 1024: "不同类型的比较对象",
    1041: "相邻的重复实现", 1042: "可多次构造的类与静态成员", 1043: "多个非原始字段",
    1046: "循环中的字符串拼接", 1048: "同一函数引用多个外部对象", 1052: "重复的字面量初始化",
    1055: "多个具体基类", 1056: "可变参数", 1061: "公开可直接写入的内部状态",
    1062: "父类引用子类", 1063: "静态初始化中创建实例", 1064: "形参数量",
    1069: "空异常处理块", 1071: "空分支", 1074: "深继承链",
    1075: "分支块外的直接跳转", 1077: "浮点数相等比较", 1078: "代码风格约定",
    1079: "基类析构方法", 1080: "连续代码行数", 1085: "注释中的多条语句",
    1086: "多个直接子类", 1087: "虚方法与析构方法", 1090: "直接读取另一类型的成员",
    1093: "多层嵌套的数据表示", 1095: "循环体再次更新条件变量", 1099: "混合命名风格",
    1106: "计算中重复使用字面量", 1107: "相邻函数重复定义同名同值的局部常量",
    1108: "两个函数读写同一组三个共享计数器", 1109: "复用同一局部控制变量",
    1111: "输入已说明但输出栏空白", 1113: "注释格式", 1114: "空白与间距",
    1115: "项目约定的文件或声明头", 1116: "行内注释与返回常量矛盾",
    1117: "函数行为说明", 1118: "负数错误的处理说明空白",
    1119: "多处无条件跳转", 1121: "独立决策数量下界", 1122: "表达式 Halstead 体积下界",
    1124: "直接嵌套深度", 1126: "变量使用范围小于声明范围",
}

# "outside" refers only to the chosen language construct. It never rules out
# other expressions of the same abstract weakness. Missing work stays open.
_ALL = set(GRAMMARS)
_CLASSES = {"java", "javascript", "typescript", "tsx", "arkts", "python", "cpp"}
_OUTSIDE = (
    ({395, 486, 491, 568, 572, 580, 581, 582, 583, 585, 586, 607}, _ALL - {"java"},
     "这组练习检查具体 Java API、修饰符或方法约定。"),
    ({1079, 1087}, _ALL - {"cpp"}, "这组练习以 C++ 的显式虚析构方法为前提。"),
    ({1075, 1119}, _ALL - {"go", "c", "cpp"}, "此处只研究显式 goto 语句。"),
    ({484}, {"go", "rust", "python", "sql"}, "所选语法没有此类隐式 switch 贯穿。"),
    ({478}, {"rust"}, "Rust 的 match 需穷尽，不能用缺少通配分支推断缺少默认处理。"),
    ({396, 397}, {"go", "c", "rust", "sql"}, "这组练习只观察显式捕获或抛出异常的语法。"),
    ({476}, {"rust", "sql"}, "安全 Rust 引用和 SQL 的 NULL 不等同于本练习的可空接收者。"),
    ({481}, {"go", "rust", "sql"}, "简单赋值不能当作此处的布尔条件值。"),
    ({482}, {"java", "go", "sql"}, "此处不接受独立的比较表达式语句。"),
    ({483}, {"rust", "go", "python", "sql"}, "所选控制结构不采用可省略花括号的单语句分支。"),
    ({584}, _ALL - (_CLASSES - {"cpp"}), "没有本练习的 try-finally 返回语法。"),
    ({1062, 1074, 1086}, _ALL - _CLASSES, "不以传统类继承来表达该练习。"),
    ({1055}, _ALL - {"python", "cpp"}, "这里检查多个具体基类，不把多个接口当作多继承。"),
    ({1063}, _ALL - {"java", "javascript", "typescript", "tsx", "arkts"},
     "这里检查显式类静态初始化块。"),
    ({1069}, _ALL - _CLASSES, "没有本练习的 catch 或 except 语句块。"),
    ({500, 1042}, {"go", "rust", "c"}, "不把包级或模块级变量视为类的静态字段。"),
    ({595, 597}, {"rust"}, "仅讨论普通引用。Rust 的引用相等性按被引用的值比较。"),
    ({597}, {"arkts"}, "未采用 JS 的装箱字符串写法，普通 string 比较按值处理。"),
    ({1024}, {"rust"}, "不纳入需要自定义跨类型比较实现的场景。"),
    ({1046}, {"c", "cpp", "rust"}, "限定不可变文本的拼接，不以可修改字符串的追加操作替代。"),
    ({1090}, {"c"}, "该练习要求带接收者的方法，不把普通 C 函数当作实例方法。"),
    ({1056}, {"rust"}, "不纳入仅适用于外部 ABI 的变参声明。"),
    ({1107}, {"sql"}, "所选 SQL 查询语法没有函数内符号常量声明，不扩展到存储过程。"),
    ({1108}, {"sql"}, "所选 SQL 查询语法没有本练习的全局变量声明与跨函数读写。"),
    ({129, 190, 191, 197, 252, 390, 462, 500, 563, 595, 597, 674, 768, 1041, 1042, 1043,
      1046, 1048, 1056, 1061, 1064, 1071, 1085, 1090, 1093, 1095, 1109, 1117, 1126}, {"sql"},
     "所选练习依赖过程式函数、局部变量、集合或对象语法，不扩展到存储过程。"),
)


def outside(cwe, language):
    return next((why for ids, langs, why in _OUTSIDE if cwe in ids and language in langs), "")


def named_languages(entry):
    """Exact labels only. Do not expand JavaScript to TypeScript or ArkTS."""
    names = {_NAMES.get(label, label) for label in entry.language_names}
    return tuple(lang for lang, label in GRAMMARS.items() if label in names)


def _write(file: Path, rows):
    with file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def cells(rows, pairs):
    if tuple(GRAMMARS) != LANGUAGES:
        raise ValueError("update the grammar matrix for the Source Flow language registry")
    index = defaultdict(list)
    for pair in pairs.values():
        index[pair.cwe, pair.language].append(pair.id)
    for row in rows:
        n = row["cwe"]
        projected = {"cwe": n, "exercise": EXERCISES.get(n, ""), "primaryEvidence": row["primaryEvidence"],
                     "coverage": row["coverage"], "languageIndependent": row["languageIndependent"]}
        for lang, grammar in GRAMMARS.items():
            if row["coverage"] == "retired":
                mark = "retired"
            elif lang == "java" and row["scoringRules"]:
                mark = "juliet"
            elif (n, grammar) in index:
                mark = "pair"
            elif outside(n, lang):
                mark = "outside"
            else:
                mark = "open"
            projected[lang] = mark
        yield projected


def stats(table, entries):
    active = [row for row in table if row["coverage"] != "retired"]
    measured = [row for row in active if row["coverage"] in {"syntax", "scored"}]
    actual = {row["cwe"] for row in measured}
    if actual != EXERCISES.keys():
        raise ValueError(f"mismatched exercise IDs: {sorted(actual ^ EXERCISES.keys())}")
    counts = {lang: Counter(r[lang] for r in measured) for lang in GRAMMARS}
    broad = [row for row in active if row["languageIndependent"]]
    explicit, missing = 0, []
    for row in measured:
        for lang in named_languages(entries[row["cwe"]]):
            explicit += 1
            if row[lang] not in {"pair", "juliet"}:
                missing.append([row["cwe"], lang])
    return {
        "notLanguageSpecific": len(broad),
        "alsoNameLanguages": sum(bool(entries[r["cwe"]].language_names) for r in broad),
        "withoutLanguageMetadata": sum(not (entries[r["cwe"]].language_classes or entries[r["cwe"]].language_names)
                                       for r in active),
        "measuredNotLanguageSpecific": sum(row["languageIndependent"] for row in measured),
        "measuredCWEs": len(measured),
        "measuredCells": sum(c["pair"] + c["juliet"] for c in counts.values()),
        "allLanguages": [row["cwe"] for row in measured
                         if all(row[lang] in {"pair", "juliet"} for lang in GRAMMARS)],
        "measuredRowCounts": {lang: dict(c) for lang, c in counts.items()},
        "explicitlyNamedWithinActive": sum(len(named_languages(entries[r["cwe"]])) for r in active),
        "explicitlyNamedWithinMeasured": explicit, "unmeasuredNamedWithinMeasured": missing,
    }


def export(out: Path, rows, pairs, rules, verification):
    """Write the human-readable table and exact per-grammar YAML used for verification."""
    table = list(cells(rows, pairs))
    _write(out / "matrix.csv", table)
    reasons = [{"cwe": row["cwe"], "language": lang, "reason": outside(row["cwe"], lang)}
               for row in table for lang in GRAMMARS if row[lang] == "outside"]
    _write(out / "outside.csv", reasons)
    directory = out / "rules"
    directory.mkdir(exist_ok=True)
    by_tag = verification["nodeKinds"]
    matches = []
    for lang, name in GRAMMARS.items():
        docs = rules[name]
        raw = ("\n---\n".join(docs) + "\n").encode()
        (directory / f"{lang}.yml").write_bytes(raw)
        for pair in pairs.values():
            if pair.language == name:
                matches.append({"cwe": pair.cwe, "language": lang, "rule": pair.id,
                                "node": by_tag[pair.id], "boundary": pair.boundary,
                                "incompleteFacts": "|".join(verification["incompleteFacts"].get(pair.id, ()))})
    _write(out / "rules.csv", sorted(matches, key=lambda v: (v["cwe"], v["rule"])))
