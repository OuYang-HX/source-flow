"""Python-specific applications of the classroom exercises."""

from textwrap import indent


def emit(add):
    def example(number, slug, message, body, positive, negative, focus, boundary):
        add("Python", number, slug, message, body, positive, negative, focus, boundary)

    example(390, "discarded-conversion", "An int conversion has an empty ValueError handler.", """
        rule:
          kind: try_statement
          pattern: |
            try:
                $N = int($S)
            except ValueError:
                pass
    """, "n = 0\ntry:\n    n = int(s)\nexcept ValueError:\n    pass",
            "n = 0\ntry:\n    n = int(s)\nexcept ValueError:\n    n = -1",
            "try:\n    n = int(s)\nexcept ValueError:\n    pass",
            "按内置 int 和 ValueError 理解。捕获后保留默认值可能符合约定。")

    example(478, "no-wildcard", "A match with integer patterns lacks a wildcard case.", """
        rule:
          kind: match_statement
          has:
            field: body
            kind: block
            has:
              kind: case_clause
              nthChild:
                position: 2
                ofRule:
                  kind: case_clause
                  has:
                    kind: case_pattern
                    has: {kind: integer}
            not:
              has:
                kind: case_clause
                has: {kind: case_pattern, regex: '^_$'}
    """, "match n:\n    case 1: score = 2\n    case 2: score = 1",
            "match n:\n    case 1: score = 2\n    case 2: score = 1\n    case _: score = 0",
            "match n:\n    case 1: score = 2\n    case 2: score = 1",
            "只看 Python 3.10 及以上的整数模式和显式通配模式。名字捕获、守卫及穷尽性需要另查。")

    example(481, "named-condition", "The entire if condition binds one name to another with a walrus.", """
        rule:
          kind: named_expression
          has: {field: value, kind: identifier}
          inside: {field: condition, kind: if_statement}
    """, "if a := b:\n    total = 1", "if a == b:\n    total = 1", "a := b",
            "海象运算符通常是有意的，只观察形态，无法由语法推断作者本想比较。")

    example(546, "open-comment", "A comment starts with a TODO or FIXME marker.", r"""
        rule:
          kind: comment
          regex: '^#[ \t]*(TODO|FIXME)\b'
    """, "# TODO: revise this example\nn = 2", "# A TODO list\nn = 2", "# TODO: revise this example",
            "待办标记可能用于文档或计划，不能说明功能缺失。")

    example(561, "unused-alternative", "A conditional expression has an unselected alternative.", """
        rule:
          kind: conditional_expression
          pattern: $LEFT if True else $RIGHT
    """, "n = 1 if True else 2", "n = 1 if ok else 2", "1 if True else 2",
            "只检查条件为 True 字面量的表达式，不能覆盖一般不可达代码。")

    for number, flag in ((570, "False"), (571, "True")):
        example(number, f"literal-{flag.lower()}", f"An if statement tests the literal {flag}.", f"""
            rule:
              kind: if_statement
              has: {{field: condition, kind: '{flag.lower()}'}}
        """, f"if {flag}:\n    score = 2", "if ready:\n    score = 2",
                f"if {flag}:\n    score = 2", "只观察完整条件为布尔字面量的分支。")

    example(595, "list-identity", "Two list displays are compared for identity.", """
        rule:
          kind: comparison_operator
          pattern: $A is $B
        constraints:
          A: {kind: list}
          B: {kind: list}
    """, "same = [a] is [b]", "same = [a] == [b]", "[a] is [b]",
            "核对作者是否期望比较内容。无意判断一般对象的相等性。")

    example(597, "string-identity", "Identity comparison uses a string literal on the right.", """
        rule:
          kind: comparison_operator
          pattern: $LEFT is $RIGHT
        constraints:
          LEFT: {kind: identifier}
          RIGHT: {kind: string}
    """, "same = grade is 'A'", "same = grade == 'A'", "grade is 'A'",
            "is 检查身份。字符串驻留、具体对象和比较意图需要额外判断。")

    example(783, "mixed-boolean", "The right operand of or is an unparenthesized and.", """
        rule:
          kind: boolean_operator
          pattern: $A or $B and $C
          has: {field: right, kind: boolean_operator}
    """, "choice = a or b and c", "choice = a or (b and c)", "a or b and c",
            "仅定位需要核对优先级的写法，将 a or (b and c) 作为读法明确的对照。")

    example(1024, "integer-string", "Equality compares an integer literal with a string literal.", """
        rule:
          kind: comparison_operator
          pattern: $N == $TEXT
          not:
            has: {nthChild: 3}
        constraints:
          N: {kind: integer}
          TEXT: {kind: string}
    """, "same = 1 == '1'", "same = 1 == 1", "1 == '1'",
            "不处理链式比较或自定义比较方法。不同字面量类型的比较也可能是刻意测试。")

    fields = "".join(f"\n    f{i}: list[int]" for i in range(6))
    example(1043, "six-containers", "A class has six annotated fields using generic container types.", """
        rule:
          kind: class_definition
          has:
            field: body
            kind: block
            has:
              kind: expression_statement
              nthChild:
                position: 6
                ofRule:
                  kind: expression_statement
                  has:
                    kind: assignment
                    has:
                      field: type
                      kind: type
                      has: {kind: generic_type}
    """, "class Page:" + fields, "class Page:" + fields.rsplit("\n", 1)[0],
            "class Page:" + fields, "上限取五。仅按类中直接声明的泛型注解计数，不推断实例究竟拥有几个对象。")

    example(1046, "loop-string-append", "A loop directly appends a literal string to a name.", """
        rule:
          kind: augmented_assignment
          pattern: $NAME += $END
          inside:
            kind: expression_statement
            inside:
              kind: block
              inside: {kind: for_statement}
        constraints:
          NAME: {kind: identifier}
          END: {kind: string}
    """, "text = ''\nfor n in items:\n    text += '.'",
            "text = ''\nfor n in items:\n    text = '.'", "text += '.'",
            "需核对左值是否为不可变字符串以及循环次数。")

    example(1048, "six-receivers", "A function calls the same method on each of six parameters.", """
        rule:
          kind: function_definition
          pattern: |
            def $F($A, $B, $C, $D, $E, $G):
                return $A.$GET() + $B.$GET() + $C.$GET() + $D.$GET() + $E.$GET() + $G.$GET()
    """, "def score(a, b, c, d, e, g):\n    return a.n() + b.n() + c.n() + d.n() + e.n() + g.n()",
            "def score(a, b, c, d, e, g):\n    return a.n() + b.n() + c.n() + d.n() + e.n() + e.n()",
            "def score(a, b, c, d, e, g):\n    return a.n() + b.n() + c.n() + d.n() + e.n() + g.n()",
            "上限为五个外部对象。仅按形参名及顺序核对，实参可能存在别名。")

    example(1052, "fraction-defaults", "Two parameters use literal decimal defaults.", """
        rule:
          kind: parameters
          has:
            kind: default_parameter
            nthChild:
              position: 2
              ofRule:
                kind: default_parameter
                has: {field: value, kind: float}
    """, "def combine(x=0.25, y=0.75):\n    return x+y",
            "def combine(x=0.25, y=RATE):\n    return x+y", "(x=0.25, y=0.75)",
            "课堂上限为每个形参表一个浮点字面量默认值。")

    base = "class Red:\n    pass\n\nclass Blue:\n    pass\n\n"
    example(1055, "two-bases", "A class names two preceding empty base classes.", """
        rule:
          kind: class_definition
          pattern: 'class $TYPE($A, $B): pass'
          follows:
            pattern: 'class $B: pass'
            follows:
              pattern: 'class $A: pass'
    """, base + "class Mix(Red, Blue): pass", base + "class Mix(Red): pass",
            "class Mix(Red, Blue): pass", "只看紧邻的简单类声明，混入类、元类和动态继承规则要另查。")

    example(1056, "variadic-arguments", "A function has a variadic positional parameter.", """
        rule:
          kind: list_splat_pattern
          inside:
            kind: parameters
            inside: {kind: function_definition}
    """, "def pick(*values):\n    return values", "def pick(values):\n    return values",
            "*values", "只看位置参数列表中的星号，不把调用时的展开或字典形参混入。")

    example(1064, "eight-parameters", "A function has at least eight plain parameters.", """
        rule:
          kind: parameters
          inside: {kind: function_definition}
          has:
            kind: identifier
            nthChild: {position: 8, ofRule: {kind: identifier}}
    """, "def score(a,b,c,d,e,f,g,h):\n    return a", "def score(a,b,c,d,e,f,g):\n    return a",
            "(a,b,c,d,e,f,g,h)", "上限为七个普通形参。未统计类型注解、默认形参和变长形参。")

    for number, outer, lead, yes, no in (
        (1069, "except_clause", "try:\n    n = 2\n", "except ArithmeticError:\n    pass",
         "except ArithmeticError:\n    raise"),
        (1071, "if_statement", "", "if ok:\n    pass", "if ok:\n    n = 1"),
    ):
        example(number, "pass-only", "The only statement in this block is pass.", f"""
            rule:
              kind: {outer}
              has:
                kind: block
                has: {{kind: pass_statement}}
                not:
                  has: {{nthChild: 2}}
        """, lead + yes, lead + no, yes, "Python 要求语句体，课堂上把只有 pass 的块视为空操作。")

    example(1077, "float-equality", "An equality comparison uses a float literal on the right.", """
        rule:
          kind: comparison_operator
          pattern: $VALUE == $NUMBER
          not:
            has: {nthChild: 3}
        constraints:
          NUMBER: {kind: float}
    """, "same = n == 0.3", "same = n < 0.3", "n == 0.3",
            "需结合类型、精度和容差要求判断，不推断比较一定错误。")

    example(1078, "inline-suite", "An if statement and its return share one line.", r"""
        rule:
          kind: if_statement
          regex: '^if [A-Za-z_]+:[ \t]+return '
          has:
            field: consequence
            has: {kind: return_statement}
    """, "def pick(ok):\n    if ok: return 1\n    return 0",
            "def pick(ok):\n    if ok:\n        return 1\n    return 0", "if ok: return 1",
            "课堂约定复合语句的主体独占一行，仅看简单条件的 return。")

    body = "".join(f"\n    n += {i}" for i in range(11))
    long = "def total(n):" + body + "\n    return n"
    example(1080, "long-function", "A function spans at least thirteen consecutive lines of code.", r"""
        rule:
          kind: function_definition
          regex: '^(?:[ \t]*[^ \t\r\n][^\r\n]*\r?\n){12}[ \t]*[^ \t\r\n]'
          not:
            has:
              stopBy: end
              any:
                - kind: comment
                - kind: string
    """, long, long.replace("\n    n += 0", ""), long,
            "一个不含注释和字符串的函数已足以超过课堂文件上限 12 个代码行。")

    example(1095, "loop-update", "A while loop directly decrements its tested counter.", """
        rule:
          pattern: |
            while $N > 0:
                $N -= 1
        constraints:
          N: {kind: identifier}
    """, "while n > 0:\n    n -= 1", "while n > 0:\n    other -= 1", "while n > 0:\n    n -= 1",
            "计数器递减往往是必要的。仅观察条件变量在循环体内更新，没有判断终止性。")

    example(1099, "mixed-names", "A parameter list combines snake_case and lowerCamelCase.", """
        rule:
          kind: parameters
          all:
            - has: {kind: identifier, regex: '^[a-z]+(_[a-z]+)+$'}
            - has: {kind: identifier, regex: '^[a-z]+([A-Z][a-z]+)+$'}
    """, "def draw(left_edge, rightEdge):\n    pass", "def draw(left_edge, right_edge):\n    pass",
            "(left_edge, rightEdge)", "仅比较普通形参表中两个 ASCII 命名风格。")

    example(1106, "repeated-factor", "Two terms of a sum share the same float factor.", """
        rule:
          pattern: $A * $RATE + $B * $RATE
        constraints:
          RATE: {kind: float}
    """, "score = a * 0.5 + b * 0.5", "score = a * RATE + b * RATE",
            "a * 0.5 + b * 0.5", "重复字面量可能仅数值相同，是否应共同演进要看约定。")

    example(1113, "comment-space", "A comment starts with a letter immediately after the hash.", """
        rule:
          kind: comment
          regex: '^#[A-Za-z]'
    """, "#Notes\nn = 2", "# Notes\nn = 2", "#Notes",
            "课堂约定井号和开头的英文字母之间留空格。")
    example(1114, "if-spacing", "An if keyword immediately precedes an opening parenthesis.", r"""
        rule:
          kind: if_statement
          regex: '^if\('
    """, "if(ok):\n    n = 1", "if (ok):\n    n = 1", "if(ok):\n    n = 1",
            "课堂约定 if 和条件括号之间有空格。")
    example(1115, "module-header", "A module starts with a function instead of a module docstring.", """
        rule:
          kind: function_definition
          nthChild: 1
          inside: {kind: module}
    """, "def choose():\n    return 1", "'Helpers.'\ndef choose():\n    return 1",
            "def choose():\n    return 1", "课堂约定模块以说明字符串开头，不检查文档的实际内容。")
    example(1117, "callable-docstring", "A function starts with a return instead of documenting its input.", """
        rule:
          kind: function_definition
          all:
            - has:
                field: parameters
                has: {kind: identifier}
            - has:
                field: body
                has: {kind: return_statement, nthChild: 1}
    """, "def scale(x):\n    return x * 3", "def scale(x):\n    'Triple x.'\n    return x * 3",
            "def scale(x):\n    return x * 3", "首句为 return 表明没有函数文档字符串。外部文档和自说明签名另行评估。")

    decisions = "def score(n):" + "".join(f"\n    if n == {i}: n += 1" for i in range(4))
    example(1121, "four-decisions", "Four direct if statements give a cyclomatic lower bound of five.", """
        rule:
          kind: function_definition
          has:
            field: body
            has:
              kind: if_statement
              nthChild: {position: 4, ofRule: {kind: if_statement}}
    """, decisions, decisions.rsplit("\n", 1)[0], decisions, "课堂上限为四，只取入口一加平列 if 数量的下界。")

    chain = " + ".join(["a"] * 11)
    example(1122, "addition-volume", "A returned addition chain has Halstead volume of at least 21.", """
        rule:
          kind: binary_operator
          pattern: $A + $B + $C + $D + $E + $F + $G + $H + $I + $J + $K
          inside: {kind: return_statement}
    """, "def f(a):\n    return " + chain, "def f(a):\n    return " + chain[:-4], chain,
            "按加号和操作数计 N，至少两种词元，体积下界 21 超过教学上限 20。")

    nested = "n = 2"
    for flag in "dcba":
        nested = f"if {flag}:\n" + indent(nested, "    ")
    example(1124, "nested-if", "Four if statements nest directly in consecutive then blocks.", """
        rule:
          pattern: |
            if $A:
                if $B:
                    if $C:
                        if $D:
                            $$$BODY
    """, nested, nested.replace("            if d:\n    ", ""), nested,
            "课堂上限为三层，只计直接嵌套的 if。")

    example(1126, "module-name", "A module-level integer is read by the next function.", """
        rule:
          kind: expression_statement
          has: {pattern: '$NAME = $N'}
          inside: {kind: module}
          nthChild: {position: 1, ofRule: {not: {kind: comment}}}
          precedes:
            kind: function_definition
            pattern: 'def $F(): return $NAME'
            has:
              field: body
              not:
                has: {nthChild: 2}
        constraints:
          NAME: {kind: identifier}
          N: {kind: integer}
    """, "n = 2\ndef choose(): return n", "def choose():\n    n = 2\n    return n", "n = 2",
            "课堂模块只有一次赋值和一个读取函数。规则只查相邻两个声明，其他引用、外部导入和反射需另行核对。")
