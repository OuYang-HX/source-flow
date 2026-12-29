"""C and C++ classroom examples with shared rules for common syntax."""
from functools import partial
from textwrap import indent


def emit(add):
    for language in ("C", "Cpp"):
        register = partial(add, language)
        _statements(register)
        _declarations(register)
        _conventions(register)
        _metrics(register)

    # The original syntax/native pack already covers the other language for
    # several constructs. Keep the grammar-specific variants separate.
    _c(partial(add, "C"))
    _cpp(partial(add, "Cpp"))
    _classes(partial(add, "Cpp"))


def _statements(add):
    add(561, "second-return", "Two return statements are consecutive siblings in a block.", """
        rule:
          kind: return_statement
          follows: {kind: return_statement}
          inside: {kind: compound_statement}
        """,
        "int choose(int n) { return n; return 0; }",
        "int choose(int n) { if (n > 0) return n; return 0; }",
        "return 0;",
        "只看同一块中紧跟另一条 return 的返回语句。带标签的语句、条件返回和跨块可达性另行分析。")

    add(563, "overwritten-local", "An int local is initialized and immediately overwritten with another literal.", """
        rule:
          kind: declaration
          pattern: int $NAME = $INITIAL;
          inside: {kind: compound_statement}
          precedes:
            kind: expression_statement
            pattern: $NAME = $NEXT;
        constraints:
          NAME: {kind: identifier}
          INITIAL: {kind: number_literal, regex: '^[0-9]+$'}
          NEXT: {kind: number_literal, regex: '^[0-9]+$'}
        """,
        "int score(void) { int points = 1; points = 2; return points; }",
        "int score(void) { int points = 1; points += 2; return points; }",
        "int points = 1;",
        "只看局部 int 声明和相邻的同名赋值，两个值均为数字串。复合赋值会读取旧值，不计入此形态。")

    for cwe, value in ((570, 0), (571, 1)):
        branch = f"if ({value}) {{ return 2; }}"
        add(cwe, f"if-{value}", f"An if condition consists of the integer literal {value}.", rf"""
            rule:
              kind: if_statement
              has: {{field: condition, regex: '^\(\s*{value}\s*\)$'}}
            """,
            f"int points(int ready) {{ {branch} return 1; }}",
            "int points(int ready) { if (ready) { return 2; } return 1; }",
            branch,
            f"仅识别条件括号中单独出现的整数 {value}，不展开宏或推导其他表达式的值。固定分支也可能用于教学演示。")

    add(1071, "empty-if", "An if statement has an empty then block.", r"""
        rule:
          kind: if_statement
          has: {field: consequence, kind: compound_statement, regex: '^\{\s*\}$'}
        """,
        "int adjust(int n) { if (n < 0) {} return n; }",
        "int adjust(int n) { if (n < 0) { n = 0; } return n; }",
        "if (n < 0) {}",
        "仅检查 if 正分支中只含空白的花括号。含注释的占位块和空分号不在此例范围。")

    add(1106, "literal-limit", "A conditional expression repeats a multi-digit literal as a comparison and a cap.", """
        rule:
          kind: conditional_expression
          pattern: '$VALUE > $CAP ? $CAP : $VALUE'
        constraints:
          VALUE: {kind: identifier}
          CAP: {kind: number_literal, regex: '^[1-9][0-9]+$'}
        """,
        "int columns(int n) { return n > 72 ? 72 : n; }",
        "int columns(int n) { enum { WIDTH = 72 }; return n > WIDTH ? WIDTH : n; }",
        "n > 72 ? 72 : n",
        "课堂约定将同一限幅表达式中重复 2 次的两位及以上十进制正整数命名。上限是否会随需求变化还需确认。")

    function = "int bonus(int won) { int extra = 3; if (won) { return extra; } return 0; }"
    add(1126, "branch-local", "An int local is initialized before an if and read only inside its then block.", """
        rule:
          pattern:
            context: 'int $F(int $FLAG) { int $X = $N; if ($FLAG) { return $X; } return $OTHER; }'
            selector: function_definition
            strictness: cst
        constraints:
          FLAG: {kind: identifier}
          X: {kind: identifier}
          N: {kind: number_literal}
          OTHER: {kind: number_literal}
        """,
        function,
        "int bonus(int won) { if (won) { int extra = 3; return extra; } return 0; }",
        function,
        "只检查完整的三语句函数体，局部变量以字面量初始化且只在正分支返回。复杂初始化的时机需另行评估。")


def _declarations(add):
    add(1041, "duplicate-functions", "Adjacent int functions have the same single parameter and return expression.", """
        rule:
          pattern:
            context: 'int $FIRST(int $ARG) { return $RESULT; }'
            selector: function_definition
            strictness: cst
          precedes:
            pattern:
              context: 'int $NEXT(int $ARG) { return $RESULT; }'
              selector: function_definition
              strictness: cst
        constraints:
          ARG: {kind: identifier}
        """,
        "int left(int n) { return n < 0 ? 0 : n; }\nint right(int n) { return n < 0 ? 0 : n; }",
        "int left(int n) { return n < 0 ? 0 : n; }\nint right(int n) { return n < 1 ? 1 : n; }",
        "int left(int n) { return n < 0 ? 0 : n; }",
        "只比较相邻的两个函数，要求各有一个同名 int 形参且仅含一条 return。表达式结构相同也可能对应独立需求。")

    fields = "struct Point a; struct Point b; struct Point c; struct Point d; struct Point e;"
    prefix = "struct Point { int x; int y; };\nstruct Path "
    add(1043, "six-struct-fields", "A struct has at least six direct field declarations with explicit struct types.", """
        rule:
          kind: field_declaration_list
          inside: {kind: struct_specifier}
          has:
            kind: field_declaration
            nthChild:
              position: 6
              ofRule:
                kind: field_declaration
                all:
                  - has: {field: type, kind: struct_specifier}
                  - has: {field: declarator, kind: field_identifier}
                  - not:
                      has: {kind: storage_class_specifier, regex: '^static$'}
        """,
        prefix + f"{{ {fields} struct Point f; }};",
        prefix + f"{{ {fields} int length; }};",
        f"{{ {fields} struct Point f; }}",
        "课堂上限为 5 条直接使用 struct 类型的非静态字段声明，每条只计一次。类型别名和嵌套字段不参与计数。")

    add(1052, "repeated-fraction", "A local declaration initializes two doubles to the same decimal fraction.", r"""
        rule:
          kind: declaration
          inside: {kind: compound_statement}
          pattern: double $A = $RATE, $B = $RATE;
        constraints:
          A: {kind: identifier}
          B: {kind: identifier}
          RATE: {kind: number_literal, regex: '^0\.[0-9]*[1-9][0-9]*$'}
        """,
        "double gap(void) { double left = 0.25, right = 0.25; return left + right; }",
        "double gap(void) { const double unit = 0.25; double left = unit, right = unit; return left + right; }",
        "double left = 0.25, right = 0.25;",
        "课堂阈值为同一局部声明中 2 个 double 变量用相同写法的十进制小数初始化，值介于 0 和 1 之间。是否共用常量取决于含义。")

    parameters = ", ".join(f"int {name}" for name in "abcdefg")
    add(1064, "eight-parameters", "A function definition has at least eight ordinary parameters.", """
        rule:
          kind: parameter_list
          inside:
            kind: function_declarator
            inside: {kind: function_definition}
          has:
            kind: parameter_declaration
            nthChild:
              position: 8
              ofRule: {kind: parameter_declaration}
        """,
        f"int first({parameters}, int h) {{ return a; }}",
        f"int first({parameters}) {{ return a; }}",
        f"({parameters}, int h)",
        "课堂上限为 7 个普通形参。只统计函数定义中直接列出的普通形参声明，不计省略号和带默认值的可选形参。")

    add(1093, "nested-structs", "Four struct definitions are nested directly through member declarations.", """
        rule:
          pattern:
            context: 'struct $NAME { struct { struct { struct { $$$FIELDS } $A; } $B; } $C; };'
            selector: struct_specifier
            strictness: cst
        """,
        "struct Page { struct { struct { struct { int row; } cell; } grid; } panel; };",
        "struct Page { struct { struct { int row; } grid; } panel; };",
        "struct Page { struct { struct { struct { int row; } cell; } grid; } panel; }",
        "课堂上限为 3 层，含外层结构体。只检查连续 3 个匿名结构体字段构成的单链，未追踪分开声明的类型。")


def _conventions(add):
    add(546, "open-comment", "A line comment in a function body begins with TODO or FIXME and a note.", r"""
        rule:
          kind: comment
          regex: '^//[ \t]*(?:TODO|FIXME)\b[ \t:.-]*[A-Za-z0-9_]'
          inside:
            kind: compound_statement
            inside: {field: body, kind: function_definition}
        """,
        "int size(void) { // TODO: check the example\n    return 2;\n}",
        "int size(void) { // The TODO list has two items\n    return 2;\n}",
        "// TODO: check the example",
        "只检查函数体顶层行注释开头的标记和后续说明，待办是否仍未完成需要核对。")

    add(1078, "mixed-braces", "An unbraced return is paired with a braced else branch.", """
        rule:
          kind: if_statement
          all:
            - has: {field: consequence, kind: return_statement}
            - has:
                field: alternative
                kind: else_clause
                has: {kind: compound_statement}
        """,
        "int points(int won) { if (won) return 2; else { return 1; } }",
        "int points(int won) { if (won) { return 2; } else { return 1; } }",
        "if (won) return 2; else { return 1; }",
        "课堂约定 if 和 else 两侧都加花括号。只识别正分支直接返回、另一侧使用块的写法。")

    add(1085, "commented-assignments", "A block comment in a function contains at least three apparent assignments.", r"""
        rule:
          kind: comment
          regex: '^/\*(?:\s*[A-Za-z_][A-Za-z_0-9]*\s*=\s*(?:0|[1-9][0-9]*)\s*;){3,}\s*\*/$'
          inside:
            kind: compound_statement
            inside: {field: body, kind: function_definition}
        """,
        "int sample(int x) { /* x = 1; x = 2; x = 3; */ return x; }",
        "int sample(int x) { /* x = 1; x = 2; */ return x; }",
        "/* x = 1; x = 2; x = 3; */",
        "课堂阈值为函数体顶层的单个块注释只含至少 3 条形如整数赋值的语句，需区分停用代码和说明性示例。")

    add(1113, "line-comment-spacing", "A line comment in a function starts with an ASCII letter immediately after //.", """
        rule:
          kind: comment
          regex: '^//[A-Za-z]'
          inside:
            kind: compound_statement
            inside: {field: body, kind: function_definition}
        """,
        "int size(void) {\n    //Count the dots.\n    return 2;\n}",
        "int size(void) {\n    // Count the dots.\n    return 2;\n}",
        "//Count the dots.",
        "课堂约定行注释标记后留空格，只看函数体顶层注释中紧接 // 的 ASCII 字母。工具指令可另作约定。")

    add(1114, "if-spacing", "The opening parenthesis immediately follows the if keyword.", r"""
        rule:
          kind: if_statement
          regex: '^if\('
        """,
        "int limit(int n) { if(n < 0) { return 0; } return n; }",
        "int limit(int n) { if (n < 0) { return 0; } return n; }",
        "if(n < 0) { return 0; }",
        "课堂约定 if 与条件左括号之间留空白，只检查关键字与括号直接相连的写法。")

    add(1115, "struct-prologue", "The block header before a top-level struct lacks the required @brief opening.", r"""
        rule:
          kind: struct_specifier
          inside: {kind: translation_unit}
          all:
            - has: {field: name, kind: type_identifier}
            - has: {field: body, kind: field_declaration_list}
            - follows:
                kind: comment
                regex: '^/\*'
                not: {regex: '^/\*\*\s+@brief\b'}
        """,
        "/* A grid cell. */\nstruct Cell { int row; };",
        "/** @brief A grid cell. */\nstruct Cell { int row; };",
        "struct Cell { int row; }",
        "课堂约定具名顶层结构体的块头注释以 /** 和 @brief 开头。只检查紧邻的前一条块注释，完全无注释时不判定。")

    function = "int f(int n) { return n < 0 ? 0 : n; }"
    add(1117, "undocumented-function", "A single-letter int function with one return lacks a preceding comment.", """
        rule:
          kind: function_definition
          inside: {kind: translation_unit}
          pattern: int $F(int $ARG) { return $VALUE; }
          not:
            follows: {kind: comment}
        constraints:
          F: {kind: identifier, regex: '^[a-z]$'}
          ARG: {kind: identifier, regex: '^[a-z]$'}
        """,
        function,
        "/** Return n with negative values clipped to zero. */\n" + function,
        function,
        "课堂约定单字母函数名和形参名应有紧邻的行为说明。只检查直接返回的单参函数，文档内容和外部声明需另行核对。")


def _metrics(add):
    # One declaration is a lower bound on the number of source lines in its file.
    lines = "\n".join(f"    int slot{i};" for i in range(1, 11))
    fields = f"struct Layout {{\n{lines}\n    int total;\n}}"
    add(1080, "long-struct", "A single top-level struct starts with at least 13 consecutive nonblank source lines.", r"""
        rule:
          kind: struct_specifier
          inside: {kind: translation_unit}
          regex: '^(?:[ \t]*[^ \t\r\n][^\r\n]*\r?\n){12}[ \t]*[^ \t\r\n]'
          not:
            any:
              - regex: '["#\\]'
              - has: {kind: comment, stopBy: end}
        """,
        fields + ";",
        f"struct Layout {{\n{lines}\n}};",
        fields,
        "课堂文件上限为 12 行。只取无注释、双引号、井号和反斜杠的顶层结构体开头连续非空行作下界，单独的括号行也计入。")

    first = "if (n == 1) return 4; if (n == 2) return 3; if (n == 3) return 2;"
    block = f"{{ {first} if (n == 4) return 1; return 0; }}"
    add(1121, "four-decisions", "Four direct if statements give a classroom cyclomatic complexity of at least five.", """
        rule:
          kind: compound_statement
          inside: {field: body, kind: function_definition}
          has:
            kind: if_statement
            nthChild: {position: 4, ofRule: {kind: if_statement}}
        """,
        "int points(int n) " + block,
        f"int points(int n) {{ {first} return 0; }}",
        block,
        "课堂上限为 4。入口计 1，每个顶层 if 加 1，仅给出结构下界，未计算含循环、短路和嵌套分支的完整控制流图。")

    terms = " + ".join(["x"] * 10)
    add(1122, "addition-volume", "Ten additions of the same identifier yield a Halstead volume of 21.", """
        rule:
          kind: binary_expression
          pattern: $X + $X + $X + $X + $X + $X + $X + $X + $X + $X + $X
          inside: {kind: return_statement}
        constraints:
          X: {kind: identifier}
        """,
        f"unsigned repeat(unsigned x) {{ return {terms} + x; }}",
        f"unsigned repeat(unsigned x) {{ return {terms}; }}",
        terms + " + x",
        "课堂上限为返回表达式的 Halstead 体积 20。10 个加号与 11 个同名操作数共 2 种词元，体积为 21 × log₂(2) = 21。")

    nested = "if (a) { if (b) { if (c) { if (d) { return 1; } } } }"
    add(1124, "four-nested-ifs", "Four if statements are nested directly in consecutive then blocks.", """
        rule:
          pattern: 'if ($A) { if ($B) { if ($C) { if ($D) { $$$BODY } } } }'
        """,
        f"int ready(int a, int b, int c, int d) {{ {nested} return 0; }}",
        "int ready(int a, int b, int c, int d) { if (a) { if (b) { if (c && d) { return 1; } } } return 0; }",
        nested,
        "课堂上限为 3 层，只检查直接嵌在正分支花括号中的连续 4 层 if，不累计循环及其他块。")


def _c(add):
    add(478, "switch-without-default", "A switch has at least two direct cases and no direct default label.", """
        rule:
          kind: switch_statement
          has:
            field: body
            kind: compound_statement
            has:
              kind: case_statement
              nthChild: {position: 2, ofRule: {kind: case_statement}}
            not:
              has:
                kind: case_statement
                has: {regex: '^default$'}
        """,
        "int points(int rank) { switch (rank) { case 1: return 2; case 2: return 1; } return 0; }",
        "int points(int rank) { switch (rank) { case 1: return 2; case 2: return 1; default: break; } return 0; }",
        "switch (rank) { case 1: return 2; case 2: return 1; }",
        "只检查当前 switch 至少有 2 个直接 case 标签且没有直接 default 的情形。末尾的返回语句也可能已处理其余值。")

    add(481, "if-assignment", "An if condition is a simple assignment between two identifiers.", """
        rule:
          kind: assignment_expression
          pattern: $LEFT = $RIGHT
          inside:
            kind: parenthesized_expression
            inside: {field: condition, kind: if_statement}
        constraints:
          LEFT: {kind: identifier}
          RIGHT: {kind: identifier}
        """,
        "int score(int ready, int next) { if (ready = next) return 1; return 0; }",
        "int score(int ready, int next) { if (ready == next) return 1; return 0; }",
        "ready = next",
        "只看整个条件为两个标识符间的赋值。使用赋值结果在 C 中合法，是否本想比较需核实。")

    add(1077, "decimal-equality", "An equality comparison has an unsuffixed decimal fraction on the right.", r"""
        rule:
          kind: binary_expression
          all:
            - has: {field: operator, regex: '^==$'}
            - has: {field: right, kind: number_literal, regex: '^[0-9]+\.[0-9]+$'}
        """,
        "int matches(double x) { double delta = x - 0.1; return delta == 0.0; }",
        "int matches(double x) { double delta = x - 0.1; return delta > -0.001 && delta < 0.001; }",
        "delta == 0.0",
        "只看右侧为无后缀十进制小数字面量的相等比较。误差能否接受及容差大小取决于计算过程和需求。")

    add(1099, "mixed-field-names", "A struct mixes snake_case and lowerCamelCase field names.", """
        rule:
          kind: field_declaration_list
          inside: {kind: struct_specifier}
          all:
            - has:
                kind: field_declaration
                has: {field: declarator, kind: field_identifier, regex: '^[a-z]+(_[a-z]+)+$'}
            - has:
                kind: field_declaration
                has: {field: declarator, kind: field_identifier, regex: '^[a-z]+([A-Z][a-z]+)+$'}
        """,
        "struct Box { int left_edge; int rightEdge; };",
        "struct Box { int left_edge; int right_edge; };",
        "{ int left_edge; int rightEdge; }",
        "只比较同一结构体中简单字段名的下划线和小驼峰写法。项目约定或外部接口可能允许两者并存。")


def _cpp(add):
    add(482, "standalone-equality", "A standalone expression compares two identifiers with ==.", """
        rule:
          kind: binary_expression
          pattern: $LEFT == $RIGHT
          inside: {kind: expression_statement}
        constraints:
          LEFT: {kind: identifier}
          RIGHT: {kind: identifier}
        """,
        "int change(int old, int next) { old == next; return old; }",
        "int change(int old, int next) { old = next; return old; }",
        "old == next",
        "只看比较结果被丢弃的独立语句。需排除重载运算符有意产生副作用，并确认作者是否希望赋值。")

    add(483, "unbraced-assignments", "An unbraced if controls one assignment and is followed by a second assignment.", """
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
        "int tint(bool on) { int a = 0, b = 0;\n  if (on)\n    a = 2;\n    b = 3;\n  return a + b;\n}",
        "int tint(bool on) { int a = 0, b = 0;\n  if (on) {\n    a = 2;\n    b = 3;\n  }\n  return a + b;\n}",
        "if (on)\n    a = 2;",
        "只检查无 else 的 if 控制单条赋值、块内紧接另一条赋值的形态。未检查缩进，需确认第 2 条是否也受条件控制。")

    switch = "switch (rank) { case 1: n = 2; case 2: n += 1; break; default: break; }"
    add(484, "adjacent-cases", "A case containing just an assignment immediately precedes another numeric case.", """
        rule:
          pattern:
            context: 'switch (x) { case $FIRST: $NAME = $VALUE; }'
            selector: case_statement
            strictness: cst
          inside:
            kind: compound_statement
            inside: {field: body, kind: switch_statement}
          precedes:
            kind: case_statement
            all:
              - has: {field: value, kind: number_literal}
              - has: {kind: expression_statement}
        constraints:
          FIRST: {kind: number_literal}
          NAME: {kind: identifier}
          VALUE: {kind: number_literal}
        """,
        f"int points(int rank) {{ int n = 0; {switch} return n; }}",
        "int points(int rank) { int n = 0; " + switch.replace("n = 2;", "n = 2; break;") + " return n; }",
        "case 1: n = 2;",
        "只看两个相邻数字 case，前者仅含一次字面量赋值，后者含表达式语句。连续执行可能出于设计。")

    add(783, "bitwise-and-comparison", "The right operand of bitwise AND is an unparenthesized inequality.", """
        rule:
          kind: binary_expression
          all:
            - has: {field: operator, regex: '^&$'}
            - has:
                field: right
                kind: binary_expression
                has: {field: operator, regex: '^!=$'}
        """,
        "bool overlaps(unsigned a, unsigned b) { return a & b != 0; }",
        "bool overlaps(unsigned a, unsigned b) { return (a & b) != 0; }",
        "a & b != 0",
        "不等比较比按位与结合得更紧。只检查右操作数直接为 != 的写法，期望的分组需结合意图判断。")

    # C++ exposes the ellipsis as an anonymous child, unlike C's variadic_parameter.
    add(1056, "variadic-function", "A function definition ends its parameter list with an ellipsis.", r"""
        rule:
          kind: parameter_list
          has: {regex: '^\.\.\.$'}
          inside:
            kind: function_declarator
            inside: {kind: function_definition}
        """,
        "int first(int n, ...) { return n; }",
        "int first(int n) { return n; }",
        "(int n, ...)",
        "仅检查形参列表直接包含的省略号，不推断模板参数包或调用点传入的实参数量。")

    add(1069, "empty-catch", "A catch clause has an empty body.", r"""
        rule:
          kind: catch_clause
          has: {field: body, kind: compound_statement, regex: '^\{\s*\}$'}
        """,
        "int score(int n) { try { if (n < 0) throw n; } catch (int) {} return n; }",
        "int score(int n) { try { if (n < 0) throw n; } catch (int) { return 0; } return n; }",
        "catch (int) {}",
        "只看花括号间没有代码或注释的 catch，是否可以忽略该异常取决于函数约定。")

    add(1075, "direct-goto", "A goto statement is a direct child of a function body.", """
        rule:
          kind: goto_statement
          inside:
            kind: compound_statement
            inside: {field: body, kind: function_definition}
        """,
        "int points(int n) { goto done; done: return n; }",
        "int points(int n) { switch (n) { case 0: goto done; default: break; } done: return n; }",
        "goto done;",
        "只看直接位于函数体的 goto。嵌套分支和 switch 中的跳转不在此例范围。")

    loop = "for (int i = 0; i < 6; i++) { i++; n++; }"
    add(1095, "extra-index-increment", "A for loop increments its index in the update clause and in the loop body.", """
        rule:
          kind: for_statement
          pattern: 'for (int $I = 0; $I < $LIMIT; $I++) { $I++; $$$REST }'
        constraints:
          I: {kind: identifier}
          LIMIT: {kind: number_literal}
        """,
        f"int steps() {{ int n = 0; {loop} return n; }}",
        "int steps() { int n = 0; for (int i = 0; i < 6; i += 2) { n++; } return n; }",
        loop,
        "只看从 0 开始、与数字字面量比较且在更新子句与循环体开头均自增的同名索引。跨步遍历也可能是有意的。")

    tail = "if (n == 5) goto yes; return false; yes: return true; }"
    block = "{ if (n == 1) goto yes; if (n == 3) goto yes; " + tail
    add(1119, "three-guarded-gotos", "At least three top-level if statements directly guard a goto.", """
        rule:
          kind: compound_statement
          inside: {field: body, kind: function_definition}
          has:
            kind: if_statement
            nthChild:
              position: 3
              ofRule:
                kind: if_statement
                has: {field: consequence, kind: goto_statement}
        """,
        "bool chosen(int n) " + block,
        "bool chosen(int n) { if (n == 1 || n == 3) goto yes; " + tail,
        block,
        "课堂上限为 2 条，限于函数体顶层 if 正分支直接包含的 goto。未统计其他跳转或判断控制流是否易读。")


def _structs(*declarations):
    """Match the last struct after its immediate predecessors, including separating semicolons."""
    previous = ""
    for declaration in declarations:
        pattern = (f"pattern:\n  context: 'struct {declaration};'\n"
                   "  selector: struct_specifier\n  strictness: cst")
        if previous:
            pattern += "\nfollows:\n  regex: '^;$'\n  follows:\n" + indent(previous, "    ")
        previous = pattern
    return "rule:\n" + indent(previous, "  ")


def _classes(add):
    add(1042, "constructible-static-field", "A simple struct contains a single writable inline static int.",
        _structs("$TYPE { inline static int $FIELD = 0; }"),
        "struct Tally { inline static int count = 0; }; Tally first, second;",
        "struct Tally { inline static const int count = 0; }; Tally first, second;",
        "struct Tally { inline static int count = 0; }",
        "按 C++17 解释仅含一个可写内联静态整数的简单结构体。它可以默认构造多次，是否应共享状态取决于接口约定。")

    tile = "struct Tile { int points() const { return 1; } };\n"
    total = ("int total(Tile a, Tile b, Tile c, Tile d, Tile e, Tile f) { "
             "return a.points() + b.points() + c.points() + d.points() + e.points() + f.points(); }")
    add(1048, "six-parameter-receivers", "A function calls the same method on each of six by-value parameters.", """
        rule:
          pattern: |
            int $TOTAL($T $A, $T $B, $T $C, $T $D, $T $E, $T $F) {
              return $A.$GET() + $B.$GET() + $C.$GET() + $D.$GET() + $E.$GET() + $F.$GET();
            }
        constraints:
          T: {kind: type_identifier}
        """,
        tile + total,
        tile + total.replace("f.points()", "e.points()"),
        total,
        "课堂上限为 5 个外部对象。只检查 6 个同类型值形参按声明顺序分别调用同名无参方法的返回表达式，不计算完整调用图。")

    counter = "struct Counter { int value; void set(int n) { value = n < 0 ? 0 : n; } }"
    add(1061, "public-bounded-field", "A struct exposes the same int field that a setter limits to nonnegative values.",
        _structs("$TYPE { int $FIELD; void $SET(int $N) { $FIELD = $N < 0 ? 0 : $N; } }"),
        counter + ";",
        "struct Counter { private: int value; public: void set(int n) { value = n < 0 ? 0 : n; } };",
        counter,
        "课堂约定内部计数必须经设值方法保持非负。只核对简单结构体中默认公开的同名字段，是否允许直接修改由接口决定。")

    add(1062, "child-typed-parameter", "A struct declares a method taking its immediately following subclass by value.",
        _structs("$BASE { void $METHOD($CHILD); }", "$CHILD : $BASE {}"),
        "struct Dot; struct Shape { void draw(Dot); }; struct Dot : Shape {};",
        "struct Dot; struct Shape { void draw(int); }; struct Dot : Shape {};",
        "struct Dot : Shape {}",
        "只检查父结构体的方法声明用相邻子类作形参类型的情形。假设类型名在当前作用域中唯一，未解析别名或跨文件引用。")

    chain = "struct Level0 {}; " + " ".join(f"struct Level{i} : Level{i-1} {{}};" for i in range(1, 9))
    add(1074, "eight-ancestors", "Eight consecutive direct inheritance clauses link nine simple structs.",
        _structs("$L0 {}", *(f"$L{i} : $L{i-1} {{}}" for i in range(1, 9))),
        chain,
        chain.replace("Level8 : Level7", "Level8 : Level6"),
        "struct Level8 : Level7 {}",
        "课堂上限为 7 个祖先。按相邻空结构体的简单类型名逐层核对 8 条直接继承关系，未统计多重继承或跨文件声明。")

    siblings = "struct Shape {}; " + " ".join(f"struct Tile{i} : Shape {{}};" for i in range(1, 12))
    add(1086, "eleven-subclasses", "At least eleven top-level structs list the same struct as a direct base.", """
        rule:
          kind: struct_specifier
          all:
            - has: {field: name, kind: type_identifier, pattern: $BASE}
            - has: {field: body, kind: field_declaration_list}
            - inside:
                kind: translation_unit
                has:
                  kind: struct_specifier
                  nthChild:
                    position: 11
                    ofRule:
                      kind: struct_specifier
                      has:
                        kind: base_class_clause
                        has: {kind: type_identifier, pattern: $BASE}
        """,
        siblings,
        siblings.replace("Tile11 : Shape", "Tile11 : Tile1"),
        "struct Shape {}",
        "课堂上限为 10 个直接子类。假设顶层类型名唯一，只统计同文件中显式列出该简单基类名的顶层结构体，排除间接子类。")

    add(1090, "adjacent-field-read", "A method reads an int field of a parameter whose type is the preceding struct.",
        _structs("$TYPE { int $FIELD; }", "$USER { int $GET($TYPE $ITEM) { return $ITEM.$FIELD; } }"),
        "struct Dot { int row; }; struct Grid { int read(Dot d) { return d.row; } };",
        "struct Dot { int row; }; struct Grid { int read(Dot d) { return 0; } };",
        "struct Grid { int read(Dot d) { return d.row; } }",
        "只看相邻结构体，用形参类型名和字段名核对直接读取。字段是否应通过访问方法公开取决于设计约定。")
