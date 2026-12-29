"""Small, inert SQLite-style queries. No connection to a database is made."""


def emit(add):
    def example(number, slug, message, body, positive, negative, focus, boundary):
        add("sql", number, slug, message, body, positive, negative, focus, boundary)

    example(369, "literal-zero-divisor", "A division in a projection uses a literal zero.", r"""
        rule:
          kind: binary_expression
          all:
            - has: {field: operator, regex: '^/$'}
            - has: {field: right, kind: literal, regex: '^0$'}
          inside: {kind: term}
    """, "SELECT 6 / 0;", "SELECT 6 / 2;", "6 / 0",
            "在 SQLite 中结果为 NULL。仅观察常量零，不能套用 Java 的整数异常结论。")

    example(478, "case-no-else", "A CASE expression has multiple WHEN clauses but no ELSE.", """
        rule:
          kind: case
          has:
            kind: keyword_when
            nthChild: {position: 2, ofRule: {kind: keyword_when}}
          not:
            has: {kind: keyword_else}
    """, "SELECT CASE n WHEN 1 THEN 'A' WHEN 2 THEN 'B' END FROM grades;",
            "SELECT CASE n WHEN 1 THEN 'A' WHEN 2 THEN 'B' ELSE 'C' END FROM grades;",
            "CASE n WHEN 1 THEN 'A' WHEN 2 THEN 'B' END",
            "SQLite 在各条件都不匹配时默认返回 NULL，是否需要显式默认值取决于查询约定。")

    example(546, "open-comment", "A line comment starts with a TODO or FIXME marker.", r"""
        rule:
          kind: comment
          regex: '^--[ \t]*(?:TODO|FIXME)\b'
    """, "-- TODO: revise the example\nSELECT 1;", "-- A list of TODO entries\nSELECT 1;",
            "-- TODO: revise the example", "标记是维护线索，不能说明待办仍未解决。")

    example(561, "repeated-when", "Two consecutive integer WHEN labels repeat in a simple CASE.", r"""
        rule:
          pattern:
            context: "SELECT CASE $ITEM WHEN $KEY THEN $ONE WHEN $KEY THEN $TWO ELSE $OTHER END;"
            selector: case
        constraints:
          KEY: {regex: '^[0-9]+$'}
    """, "SELECT CASE n WHEN 1 THEN 'A' WHEN 1 THEN 'B' ELSE 'C' END FROM grades;",
            "SELECT CASE n WHEN 1 THEN 'A' WHEN 2 THEN 'B' ELSE 'C' END FROM grades;",
            "CASE n WHEN 1 THEN 'A' WHEN 1 THEN 'B' ELSE 'C' END",
            "简单 CASE 只计算一次基表达式，两个相同整数字面量中只有第一个可能选中。")

    for number, value, label in ((570, 0, "false"), (571, 1, "true")):
        example(number, "where-" + label, f"The complete WHERE predicate is the integer {value}.", f"""
            rule:
              kind: literal
              regex: '^{value}$'
              inside: {{field: predicate, kind: where}}
        """, f"SELECT n FROM grades WHERE {value};", f"SELECT n FROM grades WHERE n = {value};",
                str(value), "只检查 WHERE 直接使用的整数 0 或 1，动态拼接查询的占位条件可能是有意的。")

    example(783, "mixed-boolean", "The right operand of OR is an unparenthesized AND in WHERE.", """
        rule:
          kind: binary_expression
          inside: {field: predicate, kind: where}
          all:
            - has: {field: operator, kind: keyword_or}
            - has:
                field: right
                kind: binary_expression
                has: {field: operator, kind: keyword_and}
    """, "SELECT n FROM t WHERE a=1 OR b=2 AND c=3;",
            "SELECT n FROM t WHERE a=1 OR (b=2 AND c=3);", "a=1 OR b=2 AND c=3",
            "只定位混用逻辑运算符的读法，优先级符合作者预期时不需要改动。")

    example(1024, "literal-types", "An integer literal is compared to a quoted string with equality.", r"""
        rule:
          kind: binary_expression
          all:
            - has: {field: left, kind: literal, regex: '^[0-9]+$'}
            - has: {field: operator, regex: '^=$'}
            - has: {field: right, kind: literal, regex: "^'[0-9]+'$"}
    """, "SELECT 2 = '2';", "SELECT 2 = 2;", "2 = '2'",
            "不含列或显式转换，仅观察存储类别不同的字面量。涉及列时还要考虑亲和性。")

    example(1052, "fraction-defaults", "Two columns have explicit decimal fraction defaults.", r"""
        rule:
          kind: column_definitions
          has:
            kind: column_definition
            nthChild:
              position: 2
              ofRule:
                kind: column_definition
                all:
                  - has: {kind: keyword_default}
                  - has: {kind: literal, regex: '^0\.[0-9]+$'}
    """, "CREATE TABLE weights (a REAL DEFAULT 0.25, b REAL DEFAULT 0.75);",
            "CREATE TABLE weights (a REAL DEFAULT 0.25, b REAL);",
            "(a REAL DEFAULT 0.25, b REAL DEFAULT 0.75)",
            "课堂上限为一次建表中的一个小数默认值。只看源码中的声明，不会建表。")

    example(1077, "decimal-equality", "An equality uses a decimal fraction on the right.", r"""
        rule:
          kind: binary_expression
          all:
            - has: {field: operator, regex: '^=$'}
            - has: {field: right, kind: literal, regex: '^[0-9]+\.[0-9]+$'}
    """, "SELECT score = 0.3 FROM grades;", "SELECT score < 0.3 FROM grades;", "score = 0.3",
            "需结合存储类别、实数误差和业务容差判断是否适合用相等比较。")

    projection = "SELECT\n" + ",\n".join(f"  {n}" for n in range(1, 13))
    example(1080, "long-projection", "A SELECT expression spans at least thirteen nonblank lines.", r"""
        rule:
          kind: select
          regex: '^(?:[^\r\n]*\S[^\r\n]*\r?\n){12}[^\r\n]*\S'
          not:
            has:
              stopBy: end
              any:
                - kind: comment
                - kind: literal
                  regex: '[\r\n]'
    """, projection + ";", projection.rsplit(",\n", 1)[0] + ";", projection,
            "课堂上限为 12 个代码行。只看单个 SELECT 中连续的非空行，排除注释和多行字面量。")

    example(1099, "mixed-columns", "Selected field names mix snake_case and lowerCamelCase.", """
        rule:
          kind: select_expression
          all:
            - has:
                kind: term
                has: {kind: field, regex: '^[a-z]+(_[a-z]+)+$'}
            - has:
                kind: term
                has: {kind: field, regex: '^[a-z]+([A-Z][a-z]+)+$'}
    """, "SELECT last_name, firstName FROM names;", "SELECT last_name, first_name FROM names;",
            "last_name, firstName", "只比较同一投影内的简单列名。外部表可以有各自的命名约定。")

    example(1106, "repeated-factor", "A projection repeats a decimal factor on two terms.", r"""
        rule:
          pattern:
            context: 'SELECT $A * $RATE, $B * $RATE;'
            selector: select_expression
        constraints:
          RATE: {regex: '^0\.[0-9]+$'}
    """, "SELECT a * 0.8, b * 0.8 FROM weights;", "SELECT a * rate, b * rate FROM weights;",
            "a * 0.8, b * 0.8", "需确认两个倍率是否属于同一可变参数，未追踪表字段来源。")

    example(1113, "comment-space", "A line comment starts immediately with a letter.", """
        rule:
          kind: comment
          regex: '^--[A-Za-z]'
    """, "--Title\nSELECT 1;", "-- Title\nSELECT 1;", "--Title",
            "课堂约定在行注释标记和开头的英文字母之间留空格。")

    example(1114, "projection-space", "Two simple column names lack a space after the comma.", """
        rule:
          kind: select_expression
          regex: '^[A-Za-z_]+,[A-Za-z_]+$'
    """, "SELECT age,name FROM names;", "SELECT age, name FROM names;", "age,name",
            "课堂约定只对这类简单列清单检查逗号后间距。")

    example(1115, "query-header", "A single statement starts a script without a purpose comment.", r"""
        rule:
          kind: statement
          inside: {kind: program}
          nthChild: 1
          has: {kind: select}
    """, "SELECT 5;", "-- Purpose: warm up\nSELECT 5;", "SELECT 5",
            "仅在首个具名节点为查询时提示缺少文件头，不验证注释内容或要求所有脚本带头部。")

    def chain(n):
        return " + ".join("1" for _ in range(n))

    example(1122, "addition-volume", "A projection has a chain of at least ten additions.", r"""
        rule:
          pattern:
            context: 'SELECT $A + $B + $C + $D + $E + $F + $G + $H + $I + $J + $K;'
            selector: binary_expression
          inside: {kind: term}
    """, "SELECT " + chain(11) + ";", "SELECT " + chain(10) + ";", chain(11),
            "按加号和操作数计 N，至少两类词元的表达式有体积下界 21，教学上限为 20。")

    def nested(n):
        return "CASE WHEN 1 THEN " * n + "1" + " END" * n

    example(1124, "nested-cases", "A projection directly nests four CASE expressions.", """
        rule:
          kind: case
          has:
            kind: case
            has:
              kind: case
              has: {kind: case}
    """, "SELECT " + nested(4) + ";", "SELECT " + nested(3) + ";", nested(4),
            "教学上限为三层。只计直接嵌套的 CASE，不将子查询或括号换算成层数。")
