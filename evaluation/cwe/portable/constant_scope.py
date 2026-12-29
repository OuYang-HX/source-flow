"""Two maintenance exercises outside the scope of the SQL query grammar."""
from string import Template
from textwrap import indent


def emit(add):
    for lang in ("Java", "JavaScript", "TypeScript", "Tsx", "arkts", "Python", "Go", "C", "Cpp", "Rust"):
        _constants(add, lang)
        _counters(add, lang)


def _unit(lang, text):
    if lang == "Java":
        return "class Lesson {\n" + indent(text, "    ") + "\n}"
    if lang == "Go":
        return "package lesson\n" + text
    return text


def _focus(lang, function):
    # An exact method span excludes its leading indentation but includes it on later lines.
    return indent(function, "    ").lstrip() if lang == "Java" else function


def _function(lang, name, args, body, result=None):
    def params(form):
        return ", ".join(form.format(arg) for arg in args)

    semi = "" if lang in ("Go", "Python") else ";"
    statements = [s + semi for s in body]
    if result:
        statements.append(result if lang == "Rust" else "return " + result + semi)
    block = indent("\n".join(statements), "    ")
    if lang == "Python":
        return f"def {name}({params('{}')}):\n" + block
    if lang == "Go":
        header = f"func {name}({params('{} int')})" + (" int" if result else "")
    elif lang == "Rust":
        header = f"fn {name}({params('{}: i32')})" + (" -> i32" if result else "")
    elif lang in ("Java", "C", "Cpp"):
        modifier = "static " if lang == "Java" else ""
        kind = "int" if result else "void"
        parameters = params("int {}") or ("void" if lang == "C" else "")
        header = f"{modifier}{kind} {name}({parameters})"
    elif lang == "JavaScript":
        header = f"function {name}({params('{}')})"
    else:
        header = f"function {name}({params('{}: number')}): " + ("number" if result else "void")
    return header + " {\n" + block + "\n}"


def _rule(lang, declarations, first, second):
    """Match the last function and bind names across its immediate siblings."""
    scope, declaration, function = {
        "Java": ("class_body", "field_declaration", "method_declaration"),
        "C": ("translation_unit", "declaration", "function_definition"),
        "Cpp": ("translation_unit", "declaration", "function_definition"),
        "Python": ("module", "expression_statement", "function_definition"),
        "Go": ("source_file", "var_declaration", "function_declaration"),
        "Rust": ("source_file", "static_item", "function_item"),
    }.get(lang, ("program", "lexical_declaration", "function_declaration"))
    chain = ""
    nodes = [(declaration, text) for text in declarations] + [(function, first), (function, second)]
    for kind, source in nodes:
        pattern = ("pattern:\n  context: |\n" + indent(_unit(lang, source), "    ") +
                   f"\n  selector: {kind}\n  strictness: cst")
        if chain:
            pattern += "\nfollows:\n" + indent(chain, "  ")
        chain = pattern
    return (f"rule:\n  inside: {{kind: {scope}}}\n" + indent(chain, "  ") +
            "\nconstraints:\n  G: {kind: identifier, not: {pattern: $F}}\n")


def _constants(add, lang):
    declaration = {
        "Java": "final int $K = $V",
        "C": "const int $K = $V",
        "Cpp": "const int $K = $V",
        "Python": "$K: Final[int] = $V",
        "Go": "const $K int = $V",
        "Rust": "const $K: i32 = $V",
        "JavaScript": "const $K = $V",
    }.get(lang, "const $K: number = $V")
    prefix = "from typing import Final\n" if lang == "Python" else ""
    shared = ("static " if lang == "Java" else "") + declaration
    if lang not in ("Go", "Python"):
        shared += ";"

    def functions(definitions):
        return (_function(lang, "$F", ["$X"], definitions, "$X + $K"),
                _function(lang, "$G", ["$Y"], definitions, "$Y - $K"))

    def sample(text):
        return Template(text).substitute(F="forward", G="backward", X="start", Y="end", K="STEP", V="12")

    first, second = functions([declaration])
    rule = _rule(lang, [], first, second) + "  K: {kind: identifier}\n  V: {regex: '^[0-9]+$'}"
    positive = prefix + _unit(lang, sample(first + "\n" + second))
    negative = prefix + _unit(lang, sample("\n".join([shared, *functions([])])))
    note = "Python 按 typing.Final 注解识别常量，不假定运行时强制只读。" if lang == "Python" else ""
    add(lang, 1107, "split-step", "Adjacent functions each define the same named numeric step.",
        rule, positive, negative, _focus(lang, sample(second)),
        "课堂约定前进和后退共用同一步长。两个相邻函数各自定义局部常量，名称和整数字面量完全相同，"
        "分别用于加减。反例集中定义一次。实际是否应同步变化需确认。" + note)


def _counters(add, lang):
    declaration, note = {
        "Java": ("public static int {} = 0;", "用公开可写的类静态字段表示共享状态。"),
        "C": ("int {} = 0;", "限定文件作用域的可写整数。"),
        "Cpp": ("int {} = 0;", "限定全局命名空间的可写整数。"),
        "Python": ("{} = 0", "限定模块赋值和函数内显式的 global 声明。"),
        "Go": ("var {} int = 0", "限定包级整数变量。"),
        "Rust": ("static {}: AtomicI32 = AtomicI32::new(0);", "按标准库模块级原子整数解释，不判断并发行为。"),
        "JavaScript": ("let {} = 0;", "限定脚本或模块顶层的 let 绑定。"),
    }.get(lang, ("let {}: number = 0;", "限定脚本或模块顶层的 let 绑定。"))
    names = ("$A", "$B", "$C")
    declarations = [declaration.format(n) for n in names]
    updates = [n + "++" for n in names]
    reads = names
    prefix = ""
    if lang == "Python":
        updates = ["global " + ", ".join(names), *(n + " += 1" for n in names)]
    elif lang == "Rust":
        prefix = "use std::sync::atomic::{AtomicI32, Ordering};\n"
        updates = [n + ".fetch_add(1, Ordering::SeqCst)" for n in names]
        reads = [n + ".load(Ordering::SeqCst)" for n in names]
    writer = _function(lang, "$F", [], updates)
    reader = _function(lang, "$G", [], [], " + ".join(reads))
    local = _function(lang, "$G", ["left", "middle", "right"], [], "left + middle + right")
    rule = (_rule(lang, declarations, writer, reader) +
            "  A: {kind: identifier}\n  B: {kind: identifier, not: {pattern: $A}}\n"
            "  C: {kind: identifier, not: {any: [{pattern: $A}, {pattern: $B}]}}")

    def sample(text):
        counters = ("RED", "BLUE", "GREEN") if lang == "Rust" else ("red", "blue", "green")
        return Template(text).substitute(F="advance", G="total", **dict(zip("ABC", counters)))

    def unit(last):
        return prefix + _unit(lang, sample("\n".join([*declarations, writer, last])))

    add(lang, 1108, "shared-counters", "Two functions update and sum the same three shared counters.",
        rule, unit(reader), unit(local), _focus(lang, sample(reader)),
        note + "课堂阈值为三个不同的零初始化计数器，紧随其后的两个函数分别将三者加一和求和。"
        "反例从形参求和。只按语法核对名称，不推断项目整体依赖或共享的必要性。")
