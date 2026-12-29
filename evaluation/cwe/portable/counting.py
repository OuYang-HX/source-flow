"""Small numerical lessons on counting bounds and discarded absolute values."""
from string import Template
from textwrap import indent


_SCRIPTS = ("JavaScript", "TypeScript", "Tsx", "arkts")


def emit(add):
    for lang in ("Java", "C", "Cpp", "Go", "Python", "Rust", *_SCRIPTS):
        _count(add, lang)
        _absolute(add, lang)

    # SQLite has no standalone expression statement. SELECT abs(x) returns a column.
    _sqlite_count(add)


def _count(add, lang):
    # Bind the loop limit to the parameter and the tally to the returned value.
    prefix, suffix = "", ""
    inclusive, exclusive = "<=", "<"
    if lang in ("Java", "C", "Cpp"):
        if lang == "Java":
            prefix, suffix = "class Lesson { ", " }"
        template = ("int $F(int $N) { int $TOTAL = 0; "
                    "for (int $I = 0; $I @ $N; $I++) { $TOTAL++; } return $TOTAL; }")
    elif lang in _SCRIPTS:
        annotation = "" if lang == "JavaScript" else ": number"
        template = (f"function $F($N{annotation}){annotation} {{ let $TOTAL = 0; "
                    "for (let $I = 0; $I @ $N; $I++) { $TOTAL++; } return $TOTAL; }")
    elif lang == "Go":
        prefix = "package lesson\n"
        template = ("func $F($N int) int { $TOTAL := 0; "
                    "for $I := 0; $I @ $N; $I++ { $TOTAL++ }; return $TOTAL }")
    elif lang == "Rust":
        inclusive, exclusive = "..=", ".."
        template = "fn $F($N: i32) -> i32 { let mut $TOTAL = 0; for $I in 0@$N { $TOTAL += 1; } $TOTAL }"
    elif lang == "Python":
        inclusive, exclusive = "$N + 1", "$N"
        template = ("def $F($N):\n    $TOTAL = 0\n    for $I in range(@):\n"
                    "        $TOTAL += 1\n    return $TOTAL")

    def example(bound):
        return Template(template.replace("@", bound)).substitute(F="count", N="n", I="i", TOTAL="total")

    body = "rule:\n  pattern: |\n" + indent(template.replace("@", inclusive), "    ")
    focus = example(inclusive)
    add(lang, 193, "inclusive-count", "The zero-based counting loop includes its upper bound.",
        body, prefix + focus + suffix, prefix + example(exclusive) + suffix, focus,
        "课堂约定 n 是非负小整数，从 0 起只计 n 个数。包含 n 会多计一次。若 n 表示最后一个值，闭区间也可合理。")


def _absolute(add, lang):
    function = "Math.abs"
    if lang in _SCRIPTS:
        annotation = "" if lang == "JavaScript" else ": number"
        template = f"function magnitude(x{annotation}){annotation} {{ @ }}"
    elif lang == "Java":
        template = "class Lesson { double magnitude(double x) { @ } }"
    elif lang == "C":
        function, template = "fabs", "#include <math.h>\ndouble magnitude(double x) { @ }"
    elif lang == "Cpp":
        function, template = "std::fabs", "#include <cmath>\ndouble magnitude(double x) { @ }"
    elif lang == "Go":
        function, template = "math.Abs", 'package lesson\nimport "math"\nfunc magnitude(x float64) float64 { @ }'
    elif lang == "Rust":
        function, template = "f64::abs", "fn magnitude(x: f64) -> f64 { @ }"
    elif lang == "Python":
        function, template = "abs", "def magnitude(x: float) -> float:\n    @"

    call = function + "(x)"
    if lang == "Python":
        ignored, used = call + "\n    return x", "return " + call
    elif lang == "Rust":
        ignored, used = call + "; x", call
    else:
        ignored, used = call + "; return x;", "return " + call + ";"
    kind = {"Java": "method_invocation", "Python": "call"}.get(lang, "call_expression")
    add(lang, 252, "discarded-absolute", "The absolute value is computed as a standalone statement.", f"""
        rule:
          pattern:
            context: '{function}($X);'
            selector: {kind}
          inside: {{kind: expression_statement}}
        constraints:
          X: {{kind: identifier}}
    """, template.replace("@", ignored), template.replace("@", used), call,
        "练习要求返回绝对值。只比较独立调用和直接返回结果，假定实参为普通数值，函数名指向标准数学函数。")


def _sqlite_count(add):
    query = ("WITH RECURSIVE ticks(i) AS (SELECT 0 UNION ALL SELECT i + 1 FROM ticks "
             "WHERE i + 1 <= 3) SELECT COUNT(*) FROM ticks")
    add("sql", 193, "inclusive-count", "The recursive count includes the upper bound when adding a row.", """
        rule:
          pattern:
            context: |
              WITH RECURSIVE $T($I) AS (SELECT 0 UNION ALL SELECT $I + 1 FROM $T
              WHERE $I + 1 <= $N) SELECT COUNT(*) FROM $T;
            selector: statement
        constraints:
          N: {kind: literal, regex: '^[1-9][0-9]*$'}
    """, query + ";", query.replace("<=", "<") + ";", query,
        "课堂约定 n 是正整数，从 0 起计 n 行。初始行已含 0，下一项仍允许等于 n 会多计一行。")
