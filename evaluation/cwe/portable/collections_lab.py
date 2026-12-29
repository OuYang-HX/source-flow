"""Small association lists, error checks and class conventions for the classroom."""

_SCRIPTS = ("JavaScript", "TypeScript", "Tsx", "arkts")


def emit(add):
    _lists(add)
    _checks(add)
    _exceptions(add)
    _fields(add)
    _blocks(add)


def _lists(add):
    # Every container retains both entries, including the repeated key.
    def entries(language, rule, source, focus, structure):
        add(language, 462, "duplicate-string-key",
            "Two key-value entries in a sequence repeat a string literal key.", rule,
            source, source.replace('"red"', '"blue"', 1), focus,
            structure + "课堂约定首列为唯一键。只比较两个条目的字符串字面量写法，"
            "不推算转义后的等值键，需确认实际用途是否允许同一键对应多项。")

    rows = 'scores[] = {{"red", 2}, {"red", 3}}'
    array_rule = """
        rule:
          pattern:
            context: 'struct Row $NAME[] = {{$KEY, $A}, {$KEY, $B}};'
            selector: init_declarator
            strictness: cst
        constraints:
          KEY: {kind: string_literal}
          A: {kind: number_literal}
          B: {kind: number_literal}
        """
    entries("C", array_rule,
            "struct Score { char color[8]; int points; };\nstruct Score " + rows + ";",
            rows, "只看省略长度的数组中两组字符串和数字初始化项。")
    entries("Cpp", array_rule,
            "#include <string>\nstruct Score { std::string color; int points; };\nScore " + rows + ";",
            rows, "只看省略长度的数组中两组字符串和数字初始化项，不推断构造函数行为。")

    items = 'List.of(Map.entry("red", 2), Map.entry("red", 3))'
    entries("Java", """
        rule:
          kind: method_invocation
          pattern: 'List.of(Map.entry($KEY, $A), Map.entry($KEY, $B))'
        constraints:
          KEY: {kind: string_literal}
        """,
        "import java.util.List;\nimport java.util.Map;\n"
        "class Lesson { List<Map.Entry<String, Integer>> scores = " + items + "; }",
        items, "仅识别 List.of 中的两个 Map.entry，需核对两个类名的绑定。")

    labels = '[["red", "rose"], ["red", "sky"]]'
    for language in _SCRIPTS:
        annotation = "" if language == "JavaScript" else ": string[][]"
        entries(language, """
            rule:
              kind: array
              pattern: '[[$KEY, $A], [$KEY, $B]]'
            constraints:
              KEY: {kind: string}
              A: {kind: string}
              B: {kind: string}
            """,
            f"const labels{annotation} = {labels};", labels,
            "只看两行各含两个字符串的数组，普通二维表也可能具有这种形状。")

    scores = '[]Score{{"red", 2}, {"red", 3}}'
    entries("Go", """
        rule:
          kind: composite_literal
          pattern: '[]$ROW{{$KEY, $A}, {$KEY, $B}}'
        constraints:
          ROW: {kind: type_identifier}
          KEY: {kind: literal_element, has: {kind: interpreted_string_literal}}
        """,
        "package lesson\ntype Score struct { Color string; Points int }\nvar scores = " + scores,
        scores, "仅看切片中两个省略元素类型的初始化项，要求首列使用双引号。")

    scores = '[("red", 2), ("red", 3)]'
    entries("Rust", """
        rule:
          kind: array_expression
          pattern: '[($KEY, $A), ($KEY, $B)]'
        constraints:
          KEY: {kind: string_literal}
        """,
        "fn lesson() { let scores = " + scores + "; }", scores,
        "只看包含两个二元组的数组，不涉及原始字符串和运行时追加的条目。")


def _checks(add):
    # Keep the calculation, test and use adjacent. A bare empty handler is a
    # separate exercise (1069) and says nothing about which error was checked.
    for language in ("Cpp", *_SCRIPTS):
        if language == "Cpp":
            signature = "#include <cmath>\ndouble root(double x)"
            declaration = "double $VALUE = std::sqrt($X);"
            check = "std::isnan"
        else:
            js = language == "JavaScript"
            signature = "function root(x)" if js else "function root(x: number): number"
            annotation = "" if js else ": number"
            declaration = f"const $VALUE{annotation} = Math.sqrt($X);"
            check = "Number.isNaN"
        assignment = declaration.replace("$VALUE", "value").replace("$X", "x")
        test = f"if ({check}(value)) {{ ; }}"
        source = f"{signature} {{ {assignment} {test} return value; }}"
        add(language, 390, "ignored-nan",
            "A square root is tested for NaN with only a null statement before returning the result.", f"""
            rule:
              pattern:
                context: 'if ({check}($VALUE)) {{ ; }}'
                selector: if_statement
                strictness: cst
              follows:
                pattern: '{declaration}'
              precedes:
                kind: return_statement
                pattern: 'return $VALUE;'
            constraints:
              X: {{kind: identifier}}
              VALUE: {{kind: identifier}}
            """,
            source, source.replace("{ ; }", "{ return 0; }"), test,
            "仅检查开平方、同名结果的 NaN 检查和原值返回连续出现，分支中只有空语句且没有 else。"
            "需核对函数绑定、输入范围以及接口是否有意让调用者接收 NaN。")

    source = ("package lesson\nimport \"strconv\"\nfunc points(text string) int {\n"
              "    n, err := strconv.Atoi(text)\n    if err != nil {}\n    return n\n}")
    add("Go", 390, "ignored-conversion",
        "A check for a non-nil error immediately after strconv.Atoi has an empty body.", """
        rule:
          pattern:
            context: 'func check() { if $ERR != nil {} }'
            selector: if_statement
            strictness: cst
          follows:
            kind: short_var_declaration
            pattern: '$N, $ERR := strconv.Atoi($TEXT)'
          precedes:
            kind: return_statement
            pattern: 'return $N'
        constraints:
          ERR: {kind: identifier}
          N: {kind: identifier}
          TEXT: {kind: identifier}
        """,
        source, source.replace("nil {}", "nil { return -1 }"), "if err != nil {}",
        "仅匹配短变量声明接收 Atoi 的两个结果后立即检查同名错误、分支留空且直接返回转换结果的写法。"
        "需确认包名绑定，以及调用者是否允许沿用转换结果。")

    source = "fn root(x: f64) -> f64 { let value = x.sqrt(); if value.is_nan() {} value }"
    add("Rust", 390, "ignored-nan",
        "An empty is_nan branch immediately follows a square root calculation.", """
        rule:
          pattern:
            context: 'fn check() { if $VALUE.is_nan() {} }'
            selector: if_expression
            strictness: cst
          inside:
            kind: expression_statement
            follows:
              kind: let_declaration
              pattern: 'let $VALUE = $X.sqrt();'
            precedes: {kind: identifier, pattern: '$VALUE'}
        constraints:
          X: {kind: identifier}
          VALUE: {kind: identifier}
        """,
        source, source.replace("() {}", "() { return 0.0; }"), "if value.is_nan() {}",
        "仅匹配 sqrt 结果绑定与同名尾表达式之间的 is_nan 空分支。需确认方法对应浮点运算，"
        "并核对 NaN 是否本来就应作为结果继续传递。")


def _exceptions(add):
    headers = "#include <exception>\n#include <stdexcept>\n"
    source = (headers + 'int points(int n) { try { if (n < 0) throw std::invalid_argument("negative"); } '
              'catch (const std::exception&) { return 0; } return n; }')
    add("Cpp", 396, "catch-exception", "A catch clause takes an unnamed const std::exception reference.", """
        rule:
          pattern:
            context: 'try {} catch (const std::exception&) { $$$BODY }'
            selector: catch_clause
        """,
        source, source.replace("const std::exception&", "const std::invalid_argument&"),
        "catch (const std::exception&) { return 0; }",
        "只看未命名的 const std::exception 引用，不推断派生类型集合。需确认这一层是否负责统一处理这些异常。")

    source = headers + "int points(int n) { if (n < 0) throw std::exception(); return n; }"
    add("Cpp", 397, "throw-exception", "A throw statement constructs std::exception without arguments.", """
        rule:
          kind: throw_statement
          pattern: 'throw std::exception();'
        """,
        source, source.replace("std::exception()", 'std::invalid_argument("negative")'),
        "throw std::exception();",
        "仅匹配当场构造并抛出 std::exception 的圆括号写法。需核对调用者是否需要区分参数错误与其他失败。")

    source = 'def points(n):\n    if n < 0:\n        raise Exception("negative")\n    return n'
    add("Python", 397, "raise-exception", "A raise statement calls Exception with one string argument.", """
        rule:
          kind: raise_statement
          pattern: 'raise Exception($MESSAGE)'
        constraints:
          MESSAGE: {kind: string}
        """,
        source, source.replace("Exception(", "ValueError("), 'raise Exception("negative")',
        "只看直接以字符串构造并抛出的 Exception，不展开别名。需确认名称指向内置异常，且调用者需要区分值错误。")


def _fields(add):
    source = "class Grades { public: inline static int limit = 8; };"
    add("Cpp", 500, "public-static-field",
        "An inline static int field directly after public lacks const.", """
        rule:
          pattern:
            context: 'class Example { inline static int $FIELD = $N; };'
            selector: field_declaration
            strictness: cst
          follows:
            regex: '^:$'
            follows: {kind: access_specifier, regex: '^public$'}
        constraints:
          FIELD: {kind: field_identifier}
          N: {kind: number_literal}
        """,
        source, source.replace("static int", "static const int"), "inline static int limit = 8;",
        "只看紧跟 public 标签、以数字初始化的 inline static int 成员。以 const 表示只读，"
        "需确认该值是否本来就允许类外修改。")

    add("JavaScript", 500, "public-static-field",
        "A class declares a public static data field with a numeric initializer.", """
        rule:
          pattern:
            context: 'class Example { static $FIELD = $N; }'
            selector: field_definition
            strictness: cst
        constraints:
          FIELD: {kind: property_identifier}
          N: {kind: number}
        """,
        "class Grades { static limit = 8; }", "class Grades { static get limit() { return 8; } }",
        "static limit = 8",
        "JavaScript 没有 final 字段修饰符。此处只对照公开静态数字字段与只有 getter 的属性，"
        "不判断运行时属性描述符或该值是否有意可写。")

    for language in ("TypeScript", "Tsx", "arkts"):
        source = "class Grades { public static limit: number = 8; }"
        add(language, 500, "public-static-field",
            "A public static number field lacks readonly.", """
            rule:
              pattern:
                context: 'class Example { public static $FIELD: number = $N; }'
                selector: public_field_definition
                strictness: cst
            constraints:
              FIELD: {kind: property_identifier}
              N: {kind: number}
            """,
            source, source.replace("static limit", "static readonly limit"), "public static limit: number = 8",
            "仅对照显式 public static 数字字段是否声明 readonly。只读修饰是声明层约束，"
            "不推断运行时属性状态，需确认是否需要公开写入。")


def _blocks(add):
    body = " {\n  let x = 0;\n  let y = 0;\n  if (ready)\n    x = 1;\n    y = 2;\n  return x + y;\n}"
    grouped = body.replace("(ready)", "(ready) {").replace("\n  return", "\n  }\n  return")
    signature = "function adjust(ready)"
    add("JavaScript", 483, "empty-if-before-assignments",
        "An if with a null statement and no else immediately precedes two assignments.", """
        rule:
          kind: if_statement
          has: {field: consequence, kind: empty_statement}
          not:
            has: {field: alternative, kind: else_clause}
          precedes:
            kind: expression_statement
            has: {kind: assignment_expression}
            precedes:
              kind: expression_statement
              has: {kind: assignment_expression}
        """,
        signature + body.replace("(ready)", "(ready);"), signature + grouped, "if (ready);",
        "只看无 else 的 if 以空分号结束、同一层紧接两条赋值的形态。缩进不决定控制范围，"
        "需核对两条赋值是否都应受条件约束。")

    # A bare semicolon as the if body is a diagnostic in TypeScript.
    signature = "function adjust(ready: boolean): number"
    for language in ("TypeScript", "Tsx", "arkts"):
        add(language, 483, "unbraced-assignments",
            "An unbraced if controls one assignment and immediately precedes another.", """
            rule:
              kind: if_statement
              has:
                field: consequence
                kind: expression_statement
                has: {kind: assignment_expression}
              not:
                has: {field: alternative, kind: else_clause}
              precedes:
                kind: expression_statement
                has: {kind: assignment_expression}
            """,
            signature + body, signature + grouped, "if (ready)\n    x = 1;",
            "仅匹配无 else 且无花括号的 if 控制一条赋值，后面紧接另一条赋值。"
            "未按缩进推断意图，需核对第二条赋值是否应与第一条受同一条件约束。")
