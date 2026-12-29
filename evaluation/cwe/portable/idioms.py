"""Additional classroom contrasts whose semantics differ among languages."""


def emit(add):
    for lang in ("JavaScript", "TypeScript", "Tsx"):
        text = "new String('A')"
        test = f"{text} === {text}"
        left = "const same = " if lang == "JavaScript" else "const same: boolean = "
        suffix = "\nconst badge = <span>{same ? 'Y' : 'N'}</span>;" if lang == "Tsx" else ""
        add(lang, 597, "boxed-strings", "Strict equality compares two newly boxed strings.", """
            rule:
              kind: binary_expression
              pattern: new String($A) === new String($B)
            constraints:
              A: {kind: string}
              B: {kind: string}
        """, left + test + ";" + suffix, left + "'A' === 'A';" + suffix, test,
            "只看标准 String 构造器包装后的两个新对象。原始字符串的严格相等比较按值处理，不应一起标记。")

    for lang in ("C", "Cpp"):
        add(lang, 597, "string-literals", "Equality directly compares two character string literals.", """
            rule:
              kind: binary_expression
              all:
                - has: {field: left, kind: string_literal}
                - has: {field: right, kind: string_literal}
                - has: {field: operator, regex: '^==$'}
        """, 'int same(void) { return "red" == "blue"; }',
            "int same(void) { return 'r' == 'b'; }", '"red" == "blue"',
            "普通字符串字面量在这里比较地址，不能由此判断文本相等。只看字面量，不推断变量类型。")
        add(lang, 595, "point-identity", "Equality directly compares the two point addresses.", """
            rule:
              pattern: 'int $F(struct $P *$A, struct $P *$B) { return $A == $B; }'
        """, "struct Point { int x; }; int same(struct Point *a, struct Point *b) { return a == b; }",
            "struct Point { int x; }; int same(struct Point *a, struct Point *b) { return a->x == b->x; }",
            "int same(struct Point *a, struct Point *b) { return a == b; }",
            "参数均为同一简单结构的指针，是否应比较成员由调用契约决定。")

    for cwe, name, typ, prefix, control in (
        (595, "point-identity", "Point", "type Point struct { X int }\n", "a.X == b.X"),
        (597, "string-identity", "string", "", "*a == *b"),
    ):
        body = "func same(a, b *" + typ + ") bool { return a == b }"
        source = "package lesson\n" + prefix + body
        go_type = "$TYPE" if cwe == 595 else "string"
        extra = "\nconstraints:\n  TYPE: {kind: type_identifier, not: {regex: '^string$'}}" if cwe == 595 else ""
        add("Go", cwe, name, "Equality compares two addresses in this exercise.",
            "rule:\n  pattern: 'func $F($A, $B *" + go_type + ") bool { return $A == $B }'" + extra,
            source, source.replace("a == b", control), body,
            "假设两个指针都有效，按地址比较与按内容比较含义不同。字符串值本身可以直接用相等运算符。")

    body = "int read(void) { int status = measure(); if (status != 0) {} return 1; }"
    add("C", 390, "ignored-status", "A nonzero result is tested immediately with an empty body.", r"""
        rule:
          kind: if_statement
          pattern: 'if ($STATUS != 0) {}'
          has: {field: consequence, kind: compound_statement, regex: '^\{\s*\}$'}
          not:
            has: {field: alternative, kind: else_clause}
          follows: {pattern: 'int $STATUS = $F();'}
    """, "int measure(void); " + body, "int measure(void); " + body.replace("{}", "{ return 0; }"),
        "if (status != 0) {}", "课堂约定返回非零表示测量失败。仅检查相邻声明及空分支，不假设任意库的错误约定。")

    add("Python", 1042, "mutable-class-attribute", "A class variable annotation is followed by two constructions.", """
        rule:
          kind: class_definition
          pattern: 'class $C: $N: ClassVar[int] = $VALUE'
          precedes:
            kind: expression_statement
            has: {pattern: '$A = $C()'}
            precedes:
              kind: expression_statement
              has: {pattern: '$B = $C()'}
        constraints:
          VALUE: {kind: integer}
    """, "from typing import ClassVar\nclass Dice: count: ClassVar[int] = 1\na = Dice()\nb = Dice()",
        "from typing import ClassVar\nclass Dice: count: ClassVar[int] = 1\na = Dice()\nb = a",
        "class Dice: count: ClassVar[int] = 1",
        "只识别 ClassVar 与紧邻的两次构造。是否同一实例及状态能否共享仍需长程分析。")

    add("sql", 1078, "select-style", "The SELECT keyword is entirely lowercase.", """
        rule:
          kind: keyword_select
          regex: '^select$'
    """, "select 1;", "SELECT 1;", "select",
        "课堂格式约定将 SELECT 关键字写成大写，大小写不改变该查询含义。")

    def grade(count):
        return "CASE " + "".join(f"WHEN rank = {n} THEN {n} " for n in range(count)) + "ELSE 0 END"

    add("sql", 1121, "case-decisions", "Four WHEN arms give a classroom decision-count lower bound of five.", """
        rule:
          kind: case
          has:
            kind: keyword_when
            nthChild: {position: 4, ofRule: {kind: keyword_when}}
    """, f"SELECT {grade(4)} FROM grades;", f"SELECT {grade(3)} FROM grades;", grade(4),
        "按单个 CASE 的入口一和每个 WHEN 一计，教学上限为四。未推导数据库执行计划或过程式 CFG。")
