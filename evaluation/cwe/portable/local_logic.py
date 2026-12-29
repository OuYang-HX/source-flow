"""Local counting and numeric function exercises. All definitions are inert text."""
from string import Template
from textwrap import indent


def emit(add):
    for language in ("C", "Cpp", "Java", "JavaScript", "TypeScript", "Tsx", "arkts", "Python", "Go", "Rust"):
        _language(add, language)


def _signature(lang, params):
    def typed(number, flag, fmt):
        return ", ".join(fmt.format(p, flag if p == "$ON" else number) for p in params)

    if lang == "Python":
        return "function_definition", "def $F(" + ", ".join(params) + "):"
    if lang == "Go":
        return "function_declaration", "func $F(" + typed("int", "bool", "{} {}") + ") int"
    if lang == "Rust":
        return "function_item", "fn $F(" + typed("i32", "bool", "{}: {}") + ") -> i32"
    if lang in ("C", "Cpp", "Java"):
        kind = "method_declaration" if lang == "Java" else "function_definition"
        flag = {"C": "int", "Cpp": "bool", "Java": "boolean"}[lang]
        return kind, "int $F(" + typed("int", flag, "{1} {0}") + ")"
    if lang == "JavaScript":
        return "function_declaration", "function $F(" + ", ".join(params) + ")"
    return "function_declaration", "function $F(" + typed("number", "boolean", "{}: {}") + "): number"


def _language(add, lang):
    def example(cwe, slug, message, params, body, control, boundary, constraints="", **names):
        kind, header = _signature(lang, params)

        def definition(text):
            inner = indent(text, "    ")
            if lang == "Python":
                return header + "\n" + inner
            return header + " {\n" + inner + "\n}"

        def unit(text):
            if lang == "Java":
                return "class Lesson {\n" + text + "\n}"
            if lang == "Go":
                return "package lesson\n" + text
            return text

        pattern = definition(body)
        rule = ("rule:\n  pattern:\n    context: |\n" + indent(unit(pattern), "      ") +
                f"\n    selector: {kind}\n    strictness: cst" + constraints)
        focus = Template(pattern).substitute(names)
        negative = Template(definition(control)).substitute(names)
        add(lang, cwe, slug, message, rule, unit(focus), unit(negative), focus, boundary)

    # Compare the same return with and without a preceding base case.
    division = "//" if lang == "Python" else "/"
    result = f"return $F($N {division} 2)" + ("" if lang in ("Python", "Go") else ";")
    guard = {
        "Python": "if $N < 2:\n    return $N",
        "Go": "if $N < 2 { return $N }",
        "Rust": "if $N < 2 { return $N; }",
    }.get(lang, "if ($N < 2) { return $N; }")
    example(674, "halve-again", "The sole return calls the same name with the parameter divided by two.",
            ("$N",), result, guard + "\n" + result,
            "只看单参数数字函数中唯一的 return，它将参数除以二后调用同名函数。反例先处理基例。"
            "不解析调用绑定、可达性或资源消耗。",
            "\nconstraints:\n  N: {kind: identifier, not: {pattern: $F}}", F="halve", N="value")

    body, control, note = _short_circuit(lang)
    # In Go the final bare return value binds as a one-item expression list.
    counter = "{kind: expression_list, has: {kind: identifier}}" if lang == "Go" else "{kind: identifier}"
    example(768, "conditional-increment", "The right operand of a short-circuit test increments a local counter.",
            ("$ON", "$LIMIT"), body, control,
            note + "左侧为假时跳过计数，反例在判断前计数。是否需要每次计数取决于设计。",
            "\nconstraints:\n  I: " + counter,
            F="tally", ON="active", LIMIT="limit", I="count")

    example(1109, "reset-counter", "Two loops with distinct bound names reuse one local counter.",
            ("$A", "$B"), _counts(lang, True), _counts(lang, False),
            "课堂分别统计金币数和用时分钟数。两个循环的上界名称不同，首次结果另存后原计数器归零再用。"
            "上界值可能相同，任务是否独立及复用意图仍需核实。",
            "\nconstraints:\n  A: {kind: identifier}\n  B: {kind: identifier, not: {pattern: $A}}"
            "\n  I: {kind: identifier}\n  SAVED: {kind: identifier, not: {pattern: $I}}",
            F="score", A="coins", B="minutes", I="count", J="elapsed", SAVED="reward")


def _short_circuit(lang):
    if lang == "Python":
        start, end = "$I = 0\n", ":\n    return $LIMIT\nreturn $I"
        return (start + "if $ON and ($I := $I + 1) > $LIMIT" + end,
                start + "$I += 1\nif $ON and $I > $LIMIT" + end, "只看 and 右侧的赋值表达式。")
    if lang == "Go":
        start, end = "$I := 0\n", " { return $LIMIT }\nreturn $I"
        return (start + "if $ON && func() bool { $I++; return $I > $LIMIT }()" + end,
                start + "$I++\nif $ON && $I > $LIMIT" + end, "只看 && 右侧直接调用的布尔闭包内对外层计数器的自增。")
    if lang == "Rust":
        start, end = "let mut $I = 0;\n", " { return $LIMIT; }\nreturn $I;"
        return (start + "if $ON && { $I += 1; $I > $LIMIT }" + end,
                start + "$I += 1;\nif $ON && $I > $LIMIT" + end, "只看 && 右侧返回布尔值的块内更新。")
    start = ("int" if lang in ("C", "Cpp", "Java") else "let") + " $I = 0;\n"
    end = " > $LIMIT) { return $LIMIT; }\nreturn $I;"
    return (start + "if ($ON && ++$I" + end, start + "++$I;\nif ($ON && $I" + end,
            "只看 && 右侧比较中的前置自增。")


def _counts(lang, reuse):
    # A saved first result makes the two roles visible independently of naming.
    if lang == "Python":
        declare, save = "{} = 0", "$SAVED = $I"
        loop = "while {0} < {1}:\n    {0} += 1"
    elif lang == "Rust":
        declare, save = "let mut {} = 0", "let $SAVED = $I"
        loop = "while {0} < {1} {{ {0} += 1; }}"
    elif lang == "Go":
        declare, save = "{} := 0", "$SAVED := $I"
        loop = "for {0} < {1} {{ {0}++ }}"
    else:
        local = "int " if lang in ("C", "Cpp", "Java") else "let "
        declare, save = local + "{} = 0", local + "$SAVED = $I"
        loop = "while ({0} < {1}) {{ {0}++; }}"
    semi = "" if lang in ("Python", "Go") else ";"
    second = "$I" if reuse else "$J"
    reset = "$I = 0" if reuse else declare.format(second)
    return "\n".join((declare.format("$I") + semi, loop.format("$I", "$A"), save + semi,
                      reset + semi, loop.format(second, "$B"), "return $SAVED - " + second + semi))
