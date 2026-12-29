"""Local Java statements for the cross-language exercises."""


def emit(add):
    def method(number, slug, message, body, yes, no, focus, boundary):
        def wrap(s):
            return "class Lesson { " + s + " }"
        add("Java", number, slug, message, body, wrap(yes), wrap(no), focus, boundary)

    method(390, "ignored-format", "A conversion result is assigned, then a format error is caught without action.", r"""
        rule:
          kind: try_statement
          all:
            - has:
                field: body
                kind: block
                has: {pattern: '$VALUE = Integer.parseInt($TEXT);'}
            - has:
                kind: catch_clause
                pattern:
                  context: 'try {} catch (NumberFormatException $PROBLEM) {}'
                  selector: catch_clause
                has: {field: body, kind: block, regex: '^\{\s*\}$'}
    """, "int read(String s) { int n = 0; try { n = Integer.parseInt(s); } catch (NumberFormatException e) {} return n; }",
           "int read(String s) { int n = 0; try { n = Integer.parseInt(s); } catch (NumberFormatException e) { return -1; } return n; }",
           "try { n = Integer.parseInt(s); } catch (NumberFormatException e) {}",
           "只看一次格式转换后直接忽略的异常，零作为约定默认值时可能合理。")

    method(395, "null-fallback", "A method call is wrapped in a catch for NullPointerException with a literal fallback.", """
        rule:
          pattern: 'try { return $X.$GET(); } catch (NullPointerException $E) { return $FALLBACK; }'
        constraints:
          X: {kind: identifier}
          FALLBACK: {kind: decimal_integer_literal}
    """, "int size(String s) { try { return s.length(); } catch (NullPointerException e) { return 0; } }",
           "int size(String s) { return s == null ? 0 : s.length(); }",
           "try { return s.length(); } catch (NullPointerException e) { return 0; }",
           "需确认异常类型解析及异常究竟发生在哪个操作，单看捕获不能定位空值来源。")

    method(483, "empty-if", "An empty if statement directly precedes two assignments.", r"""
        rule:
          kind: if_statement
          has: {field: consequence, regex: '^;$'}
          not:
            has: {field: alternative, kind: block}
          precedes:
            kind: expression_statement
            has: {kind: assignment_expression}
            precedes:
              kind: expression_statement
              has: {kind: assignment_expression}
    """, "int adjust(boolean ok, int n) { if (ok); n += 1; n += 2; return n; }",
           "int adjust(boolean ok, int n) { if (ok) { n += 1; n += 2; } return n; }",
           "if (ok);", "只涉及多余分号这一种形态，需核对后两条语句原本是否都应受同一条件约束。")

    method(484, "adjacent-cases", "A single assignment in a colon case directly precedes another case.", """
        rule:
          kind: switch_block_statement_group
          has:
            kind: expression_statement
            has: {kind: assignment_expression}
          all:
            - has:
                kind: switch_label
                has: {regex: '^case$'}
            - not:
                has: {nthChild: 3}
          precedes:
            kind: switch_block_statement_group
            has:
              kind: switch_label
              has: {regex: '^case$'}
    """, "int pick(int n) { switch (n) { case 1: n = 2; case 2: n++; break; default: break; } return n; }",
           "int pick(int n) { switch (n) { case 1: n = 2; break; case 2: n++; break; default: break; } return n; }",
           "case 1: n = 2;", "仅覆盖冒号分支，不把箭头分支当成隐式贯穿。是否故意贯穿要核对注释和逻辑。")

    method(563, "overwritten-local", "The statement immediately after an int declaration replaces its literal value.", """
        rule:
          kind: local_variable_declaration
          pattern: 'int $NAME = $A;'
          precedes:
            kind: expression_statement
            pattern: '$NAME = $B;'
        constraints:
          NAME: {kind: identifier}
          A: {kind: decimal_integer_literal}
          B: {kind: decimal_integer_literal}
    """, "int count() { int n = 2; n = 4; return n; }",
           "int count() { int n = 2; n = n + 4; return n; }", "int n = 2;",
           "只检查单名整型局部声明及紧邻的常量覆盖，其他路径需结合到达定义。")

    method(595, "fresh-comparison", "Reference equality compares two newly created objects of the same spelling.", """
        rule:
          kind: binary_expression
          pattern: 'new $TYPE() == new $TYPE()'
    """, "boolean compare() { return new Object() == new Object(); }",
           "boolean compare() { return new Object().equals(new Object()); }",
           "new Object() == new Object()", "检查是否有意比较对象身份，调用 equals 也不保证按内容比较。")

    method(607, "mutable-field", "A public static final reference directly initializes a StringBuilder.", """
        rule:
          kind: field_declaration
          pattern:
            context: 'class C { public static final StringBuilder $NAME = new StringBuilder(); }'
            selector: field_declaration
    """, "public static final StringBuilder notes = new StringBuilder();",
           "private static final StringBuilder notes = new StringBuilder();",
           "public static final StringBuilder notes = new StringBuilder();",
           "假设简单类型名指向标准库实现，仅关注这个可修改对象的直接声明。")

    method(783, "mixed-boolean", "The right operand of logical OR is an unparenthesized logical AND.", r"""
        rule:
          kind: binary_expression
          all:
            - has: {field: operator, regex: '^\|\|$'}
            - has:
                field: right
                kind: binary_expression
                has: {field: operator, regex: '^&&$'}
    """, "boolean combine(boolean a, boolean b, boolean c) { return a || b && c; }",
           "boolean combine(boolean a, boolean b, boolean c) { return a || (b && c); }",
           "a || b && c", "有无括号不一定改变含义，需核对作者想要的运算次序。")

    method(1024, "different-boxes", "An Integer value calls equals on a Long value.", """
        rule:
          pattern: 'Integer.valueOf($A).equals(Long.valueOf($B))'
    """, "boolean same(int n) { return Integer.valueOf(n).equals(Long.valueOf(n)); }",
           "boolean same(int n) { return Integer.valueOf(n).equals(Integer.valueOf(n)); }",
           "Integer.valueOf(n).equals(Long.valueOf(n))",
           "假设两个简单类型名指向 java.lang，包装类型不同会使 equals 不按普通数值比较。")

    method(1093, "nested-lists", "A method parameter has four nested single-argument generic types.", """
        rule:
          kind: generic_type
          inside: {field: type, kind: formal_parameter}
          pattern:
            context: 'class C { $T<$U<$V<$W<$X>>>> field; }'
            selector: generic_type
    """, "void draw(List<List<List<List<Point>>>> points) {}",
           "void draw(List<List<List<Point>>> points) {}", "List<List<List<List<Point>>>>",
           "课堂上限为同一形参类型的三层泛型，需结合数据模型判断复杂度是否必要。")

    method(1095, "extra-index-increment", "A for loop increments the same counter in its body and update clause.", """
        rule:
          pattern: 'for (int $I = 0; $I < $LIMIT; $I++) { $I++; }'
        constraints:
          I: {kind: identifier}
    """, "void advance(int n) { for (int i = 0; i < n; i++) { i++; } }",
           "void advance(int n) { for (int i = 0; i < n; i++) { n--; } }",
           "for (int i = 0; i < n; i++) { i++; }",
           "只观察计数器的两次更新。步长为二可能是有意的，未推断循环次数。")

    method(1099, "parameter-styles", "The same parameter list mixes snake_case and lowerCamelCase.", """
        rule:
          kind: formal_parameters
          all:
            - has:
                kind: formal_parameter
                has: {field: name, regex: '^[a-z]+(_[a-z]+)+$'}
            - has:
                kind: formal_parameter
                has: {field: name, regex: '^[a-z]+([A-Z][a-z]+)+$'}
    """, "void draw(int left_edge, int rightEdge) {}", "void draw(int leftEdge, int rightEdge) {}",
           "(int left_edge, int rightEdge)", "仅比较同一形参表内两种 ASCII 命名风格，不推断全局命名规范。")

    method(1106, "repeated-factor", "Two products in an addition share the same decimal literal.", """
        rule:
          pattern: '$X * $RATE + $Y * $RATE'
        constraints:
          RATE: {kind: decimal_floating_point_literal}
    """, "double blend(int a, int b) { return a * 0.75 + b * 0.75; }",
           "double blend(int a, int b) { final double rate = 0.75; return a * rate + b * rate; }",
           "a * 0.75 + b * 0.75", "相同字面量不一定表达同一参数，需确认两个倍率是否一起变化。")

    method(1126, "branch-local", "A local literal is read only in one branch of a short method.", """
        rule:
          pattern:
            context: 'class C { int $M(boolean $OK) { int $X = $V; if ($OK) { return $X; } return $OTHER; } }'
            selector: method_declaration
            strictness: cst
        constraints:
          V: {kind: decimal_integer_literal}
          OTHER: {kind: decimal_integer_literal}
    """, "int choose(boolean ok) { int n = 2; if (ok) { return n; } return 0; }",
           "int choose(boolean ok) { int n = 2; if (ok) { return n; } return n; }",
           "int choose(boolean ok) { int n = 2; if (ok) { return n; } return 0; }",
           "限制为完整的三语句方法。一般代码需要排除遮蔽、其他读取和初始化副作用。")
