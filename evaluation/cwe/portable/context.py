"""Classroom cases that need different syntax for the same question."""


def emit(add):
    for lang in ("JavaScript", "TypeScript", "Tsx", "arkts"):
        function = "function points(n)" if lang == "JavaScript" else "function points(n: number): number"
        prefix = function + " { try { return Math.abs(n); } "
        caught = "catch (error) { return 0; }"
        narrowed = "catch (error) { if (error instanceof RangeError) { return 0; } throw error; }"
        add(lang, 396, "all-errors", "An unfiltered catch immediately returns a number.", """
            rule:
              kind: catch_clause
              pattern:
                context: 'try {} catch ($E) { return $N; }'
                selector: catch_clause
                strictness: cst
            constraints:
              E: {kind: identifier}
              N: {kind: number}
        """, prefix + caught + " }", prefix + narrowed + " }", caught,
            "不要求 catch 带类型。只提示任意异常均直接返回同一数字的写法，需核对允许恢复的异常范围。")

        throw = "throw new Error('negative');"
        source = function + " { if (n < 0) { " + throw + " } return n; }"
        add(lang, 397, "generic-error", "A throw statement creates a generic Error with a text argument.", """
            rule:
              kind: throw_statement
              pattern: 'throw new Error($TEXT);'
            constraints:
              TEXT: {kind: string}
        """, source, source.replace("new Error", "new RangeError"), throw,
            "以标准 Error 为例，类别名遮蔽、特定错误码和接口约定可能改变结论。")

    declaration = "class Page:\n    count: ClassVar[int] = 0"
    add("Python", 500, "writable-class-variable", "A public name is annotated as a writable integer ClassVar.", """
        rule:
          kind: assignment
          pattern: '$FIELD: ClassVar[int] = $N'
          inside:
            kind: expression_statement
            inside:
              kind: block
              inside: {kind: class_definition}
        constraints:
          FIELD: {kind: identifier, regex: '^[A-Za-z]'}
          N: {kind: integer}
    """, "from typing import ClassVar\n" + declaration, "from typing import ClassVar\n" + declaration.replace("count", "_count"),
        "count: ClassVar[int] = 0", "按 Python 的公开命名惯例观察 ClassVar。类型注解和下划线不提供运行时访问控制。")

    for lang in ("C", "Cpp"):
        intro = "enum Season { SPRING, FALL }; enum Axis { X, Y }; "
        compare = "int same(enum Season a, enum Axis b) { return a == b; }"
        add(lang, 1024, "unrelated-enums", "A comparison uses parameters with two differently named enum tags.", """
            rule:
              kind: function_definition
              pattern: 'int $F(enum $A $X, enum $B $Y) { return $X == $Y; }'
              not:
                pattern: 'int $F(enum $TYPE $X, enum $TYPE $Y) { return $X == $Y; }'
        """, intro + compare, intro + compare.replace("enum Axis", "enum Season"), compare,
            "限定 C 或 C++17 的普通枚举。整数表示可能相同，两个枚举的含义是否可以比较需查接口。")
    add("Go", 1024, "boxed-literals", "Two interface values wrap literal operands of distinct types.", """
        rule:
          kind: binary_expression
          pattern: any($N) == any($S)
        constraints:
          N: {kind: int_literal}
          S: {kind: interpreted_string_literal}
    """, 'package lesson\nfunc same() bool { return any(1) == any("1") }',
        "package lesson\nfunc same() bool { return any(1) == any(1) }", 'any(1) == any("1")',
        "按 Go 1.18 之后的预声明 any 解释，两边的动态类型不同。需排除同名声明。")

    struct = "struct Box { int (*read)(void); }; "
    total = ("int total(struct Box a, struct Box b, struct Box c, struct Box d, struct Box e, struct Box f) "
             "{ return a.read() + b.read() + c.read() + d.read() + e.read() + f.read(); }")
    add("C", 1048, "six-callbacks", "A sum calls one named field on each of six structure parameters.", """
        rule:
          pattern: |
            int $F(struct $T $A, struct $T $B, struct $T $C, struct $T $D, struct $T $E, struct $T $G) {
              return $A.$R() + $B.$R() + $C.$R() + $D.$R() + $E.$R() + $G.$R();
            }
    """, struct + total, struct + total.replace("f.read()", "e.read()"), total,
        "按六个结构体参数及回调字段的名字计，不能说明实际有六种不同的函数目标。")

    record = "struct Counter { int value; };"
    setter = "void update(struct Counter *counter, int n) { counter->value = n < 0 ? 0 : n; }"
    add("C", 1061, "exposed-count", "A concrete field declaration accompanies a setter clamping its value.", """
        rule:
          pattern: 'void $F(struct $T *$OBJ, int $N) { $OBJ->$FIELD = $N < 0 ? 0 : $N; }'
          follows:
            regex: '^;$'
            follows:
              pattern:
                context: 'struct $T { int $FIELD; };'
                selector: struct_specifier
    """, record + " " + setter, record + " " + setter.replace("n < 0 ? 0 : n", "n"), setter,
        "假定声明对调用方可见且非负约束应集中执行。只有看到设值函数的限幅，才有本练习的封装线索。")
