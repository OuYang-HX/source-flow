"""Check explicit classroom notes against the code immediately beside them."""
from string import Template
from textwrap import indent

from .local_logic import _signature


def emit(add):
    for lang in ("Java", "C", "Cpp", "Python", "Go", "Rust", "JavaScript", "TypeScript", "Tsx", "arkts", "sql"):
        marker = {"Python": "#", "sql": "--"}.get(lang, "//")
        comment = "line_comment" if lang in ("Java", "Rust") else "comment"
        _headers(add, lang, marker, comment)
        _constant(add, lang, marker, comment)


def _unit(lang, text):
    if lang == "Java":
        return "class Lesson {\n" + text + "\n}"
    if lang == "Go":
        return "package lesson\n" + text
    return text


def _function(lang, body, params=("$N",)):
    kind, header = _signature(lang, params)
    if lang == "Python":
        return kind, header + "\n" + indent(body, "    ")
    if lang == "C" and not params:
        header = header.replace("()", "(void)")
    return kind, header + " {\n" + indent(body, "    ") + "\n}"


def _headers(add, lang, marker, comment):
    def example(cwe, slug, message, note, detail, labels, body, query, boundary, constraints="", **names):
        if lang == "sql":
            selector, pattern = "statement", query
        else:
            selector, pattern = _function(lang, body)
        context = indent(_unit(lang, pattern), "        ")
        rule = (f"rule:\n  kind: {comment}\n  regex: '^{marker}[ \\t]+{labels}[ \\t]*\\r?$'\n"
                f"  precedes:\n    pattern:\n      context: |\n{context}\n"
                f"      selector: {selector}\n      strictness: cst" + constraints)
        focus = marker + " " + note
        code = Template(pattern).substitute(names)
        positive = _unit(lang, focus + "\n" + code)
        negative = _unit(lang, focus + " " + detail + "\n" + code)
        add(lang, cwe, slug, message, rule, positive, negative, focus, boundary)

    semi = "" if lang in ("Python", "Go") else ";"
    example(1111, "empty-output", "The input is documented but the output field is empty.",
            "Input: length in meters. Output:", "Length in centimeters.",
            r"Input:[ \t]+\S[^:\r\n]*[ \t]+Output:", "return $N * $RATE" + semi,
            "SELECT $N * $RATE AS $F FROM $TABLE;",
            "课堂要求在整数倍换算代码前的单行注释中同时说明输入和输出。只看已写输入且 Output 留空的情况，"
            "不检查其他文档或单位是否正确。",
            "\nconstraints:\n  RATE: {regex: '^[1-9][0-9]{0,2}$'}",
            F="centimeters", N="meters", RATE="100", TABLE="lengths")

    guard = {
        "Python": "if $N < 0:\n    return -1",
        "Go": "if $N < 0 { return -1 }",
        "Rust": "if $N < 0 { return -1; }",
    }.get(lang, "if ($N < 0) { return -1; }")
    action = "Use NULL." if lang == "sql" else "Return -1."
    example(1118, "empty-handling", "A negative input is labeled as an error but the handling field is empty.",
            "Error: negative count. Handling:", action,
            r"Error:[ \t]+negative[ \t]+\S[^:\r\n]*[ \t]+Handling:", guard + "\nreturn $N" + semi,
            "SELECT CASE WHEN $N < 0 THEN NULL ELSE $N END AS $F FROM $TABLE;",
            "课堂约定负数为错误，要求邻接的单行说明写明处理方式。只看明确标出负数错误却留空 Handling 的情形。"
            + ("CASE 将该行的值改为 NULL。" if lang == "sql" else "函数用 −1 表示错误。"),
            F="checkedCount", N="count", TABLE="rounds")


def _constant(add, lang, marker, comment):
    # Keep the comment on the same physical line. Adjacent siblings alone
    # could also associate a comment on the next line with this return.
    focus = marker + " Returns 0."
    start = r"[1-9][0-9]{0,2}"
    ending = rf"[ \t]+{marker}[ \t]+Returns[ \t]+0\.[ \t]*"
    if lang == "sql":
        code = "SELECT 7 " + focus + "\nAS points;"
        previous = "literal"
        parent = "term"
        same_line = "^" + start + ending + r"\r?\n"
    else:
        semi = "" if lang in ("Python", "Go") else ";"
        _, pattern = _function(lang, "return 7" + semi + " " + focus, ())
        code = _unit(lang, Template(pattern).substitute(F="points"))
        previous = "expression_statement" if lang == "Rust" else "return_statement"
        parent = {
            "C": "compound_statement", "Cpp": "compound_statement", "Go": "statement_list",
            "Python": "block", "Rust": "block", "Java": "block",
        }.get(lang, "statement_block")
        same_line = r"^\s*(?:\{\s*)?return[ \t]+" + start + semi + ending + r"\s*\}?$"
    rule = (f"rule:\n  kind: {comment}\n  follows: {{kind: {previous}}}\n"
            f"  inside:\n    kind: {parent}\n    regex: '{same_line}'")
    if lang == "sql":
        rule += "\n    has: {field: value, kind: literal}"
    add(lang, 1116, "claims-zero", "The inline comment says zero beside a positive integer literal.",
        rule, code, code.replace("Returns 0.", "Returns 7."), focus,
        "只看同一行明确写着 Returns 0. 的注释与 1 至 999 的十进制整数字面量。"
        "假定直接返回整数，不分析类型转换，也不判断应修改代码还是注释。")
