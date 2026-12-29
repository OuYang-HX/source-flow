"""Arithmetic teaching contrasts. No assumption about callers or runtime values.

The Java baseline has its own paired SARD evaluation and rule IDs. These
narrow examples extend the vocabulary to other grammars, without reusing
its grades. The SQLite literal division contrast lives in sql.py.
"""


def emit(add):
    for language in ("C", "Cpp", "Go", "Rust", "Python", "JavaScript", "TypeScript", "Tsx", "arkts"):
        _language(add, language)


def _language(add, lang):
    ecma = lang in {"JavaScript", "TypeScript", "Tsx", "arkts"}

    def unit(number, slug, message, template, positive, negative, boundary, *, prefix="", control=None):
        """Match just a small function, so numeric context stays visible."""
        def wrap(expression):
            return template.replace("@", expression)
        pattern = (wrap(positive).replace("lesson", "$FUNC").replace("item", "$ITEM")
                   .replace("scores", "$SCORES"))
        if number == 129:
            pattern = pattern.replace("2, 3", "$FIRST, $SECOND")
        body = "rule:\n  pattern: |\n" + "\n".join("    " + line for line in pattern.splitlines())
        if number == 129:
            body += "\nconstraints:\n  FIRST: {regex: '^[0-9]+$'}\n  SECOND: {regex: '^[0-9]+$'}"
        if lang == "Go":
            prefix = "package lesson\n" + prefix
        yes = wrap(positive)
        no = (control or template).replace("@", negative)
        add(lang, number, slug, message, body, prefix + yes, prefix + no, yes, boundary)

    def js_function(argtype, result):
        if lang == "JavaScript":
            return "function lesson(item) { return @; }"
        return f"function lesson(item: {argtype}): {result} {{ return @; }}"

    if ecma:
        index = js_function("number", "number")
        # Use a concrete array in this classroom contrast. The expression
        # alone cannot decide whether a numeric property is a valid index.
        index = index.replace("return", "const scores = [2, 3]; return")
    else:
        index = {
            "C": "int lesson(int item) { int scores[2] = {2, 3}; return @; }",
            "Cpp": "int lesson(int item) { int scores[2] = {2, 3}; return @; }",
            "Go": "func lesson(item int) int { scores := [2]int{2, 3}; return @ }",
            "Rust": "fn lesson(item: usize) -> i32 { let scores = [2, 3]; @ }",
            "Python": "def lesson(item):\n    scores = [2, 3]\n    return @",
        }[lang]
    caveat = ("负下标可能合法。" if lang == "Python" else
              "超界读取通常得到 undefined。" if ecma else "下标和边界检查语义依赖具体语言。")
    unit(129, "two-scores", "The two-score exercise returns an element selected by its parameter.",
         index, "scores[item]", "scores[1]",
         caveat + "只看两元素练习，不能断定参数来源、上下界或是否已经校验。")

    if ecma:
        arithmetic = js_function("number", "Uint8Array")
        bounded = "new Uint8Array([@])"
        narrow = "new Uint8Array([item])"
        wider = "[item]"
        width = "仅观察把 number 运算结果写入 Uint8Array 的八位转换，普通加减本身不进行八位回绕。"
        conversion_note = "课堂形参按 number 理解，写入 Uint8Array 发生无符号八位转换，普通数组作为对照。"
    elif lang == "Python":
        arithmetic = "def lesson(item):\n    return @"
        bounded = "@"
        narrow = "np.uint16(item).astype(np.uint8)"
        wider = "np.uint16(item).astype(np.uint16)"
        width = "限声明为 np 的 NumPy 定宽标量课堂形式，不将 Python 普通 int 视为定宽。"
        conversion_note = "只观察 NumPy 的 uint16 到 uint8 显式转换，不将 Python 普通 int 视为定宽。"
    elif lang == "Rust":
        arithmetic = "fn lesson(item: u8) -> u8 { @ }"
        bounded = "@"
        narrow, wider = "item as u8", "item as u16"
        width = "按 u8 解释，是否检查溢出受构建设置影响。"
        conversion_note = "u16 先显式转换为 u8，再恢复到 u16，第二次转换不会恢复已丢失的高位。"
    elif lang == "Go":
        arithmetic = "func lesson(item uint8) uint8 { return @ }"
        bounded = "@"
        narrow, wider = "uint8(item)", "uint16(item)"
        width = "显式指明 uint8，需核对参数范围及是否需要模运算。"
        conversion_note = "对照 uint16 保持原宽度和先转换为 uint8 再返回的写法。"
    else:
        arithmetic = "unsigned char lesson(unsigned char item) { return @; }"
        bounded = "@"
        if lang == "Cpp":
            narrow, wider = "static_cast<unsigned char>(item)", "static_cast<unsigned int>(item)"
        else:
            narrow, wider = "(unsigned char)item", "(unsigned int)item"
        width = "中间计算受整数提升影响，返回时才转换到 unsigned char，具体宽度由平台决定。"
        conversion_note = "先在表达式中把 unsigned int 转为 unsigned char，再返回 unsigned int。具体宽度取决于平台。"

    imports = "import numpy as np\n" if lang == "Python" else ""
    for number, sign, action in ((190, "+", "increase"), (191, "-", "decrease")):
        expr = f"item {sign} 1"
        control = "item"
        if lang == "Python":
            expr = f"np.uint8(item) {sign} np.uint8(1)"
            control = "np.uint8(item)"
        else:
            expr, control = bounded.replace("@", expr), bounded.replace("@", control)
        unit(number, action, f"The fixed-width exercise uses a one-unit {action}.",
             arithmetic, expr, control, width + "未证明实际结果越界。", prefix=imports)

    conversion = {
        "C": "unsigned int lesson(unsigned int item) { return @; }",
        "Cpp": "unsigned int lesson(unsigned int item) { return @; }",
        "Rust": "fn lesson(item: u16) -> u16 { (@) as u16 }",
        "Go": "func lesson(item uint16) uint16 { return uint16(@) }",
    }.get(lang, arithmetic)
    unit(197, "narrow-value", "The exercise explicitly stores a parameter in a narrower representation.",
         conversion, narrow, wider,
         conversion_note + "是否有数值损失取决于原始范围。", prefix=imports,
         control=js_function("number", "number[]") if ecma else None)

    if ecma:
        division = js_function("number", "number")
        meaning = "按 Number 除法解释，分母为零可能得到无穷值，不能套用整数异常语义。"
    else:
        division = {
            "C": "int lesson(int item) { return @; }",
            "Cpp": "int lesson(int item) { return @; }",
            "Go": "func lesson(item int) int { return @ }",
            "Rust": "fn lesson(item: i32) -> i32 { @ }",
            "Python": "def lesson(item):\n    return @",
        }[lang]
        meaning = "按普通数值处理，错误表现由具体语言的除法语义决定。"
    unit(369, "twelve-parts", "The divisor of twelve is the sole function parameter.",
         division, "12 / item", "12 / 3", meaning + "未判断分母是否为零。")

    if lang == "Rust":
        # Safe Rust references cannot be null. Option is a separate exercise.
        return
    if lang in ("C", "Cpp"):
        unit(476, "point-x", "The point exercise reads a coordinate through its pointer parameter.",
             "int lesson(const struct Point *item) { return @; }", "item->x", "item ? item->x : 0",
             "只比较点坐标练习中的直接读取和显式条件表达式。参数可能由调用者保证非空。",
             prefix="struct Point { int x; };\n")
    elif lang == "Go":
        unit(476, "point-x", "The point exercise reads a coordinate through its pointer parameter.",
             "func lesson(item *Point) int { @ }", "return item.X",
             "if item == nil { return 0 }; return item.X",
             "只比较直接字段读取和显式 nil 分支，不核对调用约定。",
             prefix="type Point struct { X int }\n")
    elif lang == "Python":
        unit(476, "point-x", "The point exercise reads an attribute of its sole parameter.",
             "def lesson(item):\n    return @", "item.x", "item.x if item is not None else 0",
             "若传入 None，属性读取会失败。Python 的属性访问并非原生指针解引用。")
    else:
        js = lang == "JavaScript"
        unit(476, "label-length", "The length exercise reads a member without a runtime null check.",
             js_function("string | null", "number"), "item.length" if js else "item!.length",
             "item === null ? 0 : item.length",
             "调用约定允许字符串或 null，源码本身未声明参数类型。" if js else
             "参数声明允许 null，非空断言本身不能代替运行时检查。仍需核对实参。")
