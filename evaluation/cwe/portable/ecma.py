"""Small ECMAScript-family exercises, parsed separately under each grammar."""

# Keep the original hand-written cases in syntax/scripts.yml.
_IN_SCRIPTS = {
    "JavaScript": {478, 481, 570, 595, 1024, 1069},
    "TypeScript": {484, 571, 1056, 1071, 1077, 1095},
}


def emit(add):
    for language in ("JavaScript", "TypeScript", "Tsx", "arkts"):
        _language(add, language)


def _language(add, language):
    js = language == "JavaScript"

    def fn(name, params, body, result="number"):
        # The examples use only simple, comma-separated named parameters.
        if js:
            params = ", ".join(p.partition(":")[0] for p in params.split(", "))
        annotation = "" if js else f": {result}"
        return f"function {name}({params}){annotation} {{ {body} }}"

    def case(cwe, slug, message, rule, source, before, after, boundary, *, focus=None):
        """Make the contrast explicit, leaving all surrounding code unchanged."""
        if cwe in _IN_SCRIPTS.get(language, ()):
            return
        if source.count(before) != 1:
            raise ValueError(f"ambiguous change in {language} {slug}")
        add(language, cwe, slug, message, rule, source, source.replace(before, after),
            focus or before, boundary)

    _control(case, fn, language)
    _functions(case, fn, js)
    _classes(case, fn, js)
    _conventions(case, fn, js)
    _metrics(case, fn)


def _control(case, fn, language):
    switch = "switch (rank) { case 1: return 4; case 2: return 2; }"
    case(478, "switch-without-default",
         "A switch contains at least one case and no default clause.",
         """
         rule:
           kind: switch_statement
           has:
             field: body
             kind: switch_body
             has: {kind: switch_case}
             not:
               has: {kind: switch_default}
         """,
         fn("score", "rank: number", switch + " return 0;"),
         "case 2: return 2;", "case 2: return 2; default: break;",
         "只看当前 switch 的直接分支。还需核对允许的名次和末尾的返回值是否已覆盖所有其他情况。",
         focus=switch)

    if language == "arkts":
        # Keep the assignment out of a control condition in the .ets exercise.
        same = fn("same", "first: boolean, second: boolean", "return first = second;", "boolean")
        case(481, "returned-assignment",
             "A boolean function returns an assignment of its second boolean parameter to its first.",
             """
             rule:
               kind: function_declaration
               pattern: 'function $F($A: boolean, $B: boolean): boolean { return $A = $B; }'
             constraints:
               A: {kind: identifier}
               B: {kind: identifier}
             """,
             same, "first = second", "first === second",
             "课堂要求判断两个布尔值是否相同。赋值表达式返回的是第二个参数的值，实际是否想比较仍需核实函数约定。",
             focus=same)
    else:
        case(481, "if-assignment",
             "An if condition consists of an assignment between two identifiers.",
             """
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
             fn("match", "first: boolean, second: boolean", "if (first = second) { return 1; } return 0;"),
             "first = second", "first === second",
             "只看整个条件是两个名字之间的赋值。布尔赋值也能产生条件值，是否原想比较需核对意图。")

    case(482, "discarded-equality",
         "A standalone statement discards a strict equality comparison of two identifiers.",
         """
         rule:
           kind: binary_expression
           pattern: $LEFT === $RIGHT
           inside: {kind: expression_statement}
         constraints:
           LEFT: {kind: identifier}
           RIGHT: {kind: identifier}
         """,
         fn("update", "current: number, next: number", "current === next; return current;"),
         "current === next", "current = next",
         "仅检查直接成句且两边都是标识符的严格相等比较。结果被丢弃，是否需要赋值取决于函数约定。")

    case(484, "case-fallthrough",
         "A case containing only a simple assignment is immediately followed by another case.",
         """
         rule:
           kind: switch_case
           has:
             field: body
             kind: expression_statement
             has:
               kind: assignment_expression
               has: {field: left, kind: identifier}
           not:
             has: {nthChild: 3}
           precedes: {kind: switch_case}
         """,
         fn("points", "rank: number",
            "let n = 0; switch (rank) { case 1: n = 2; case 2: n += 1; break; default: break; } return n;"),
         "case 1: n = 2;", "case 1: n = 2; break;",
         "要求第一支只有一条赋值且紧邻另一 case。仍需核对第一名是否应该再得到第二名的分数。")

    case(561, "short-circuit-right",
         "A literal false left operand of && prevents evaluation of its right operand.",
         """
         rule:
           kind: binary_expression
           pattern: false && $RIGHT
           inside: {kind: return_statement}
         """,
         fn("qualifies", "open: boolean, score: number", "return false && score > 5;", "boolean"),
         "false && score > 5", "open && score > 5",
         "只检查直接返回的短路与表达式。左边是字面量 false 时不会求值右边，需确认是否有意暂时停用该判断。")

    case(563, "overwritten-initializer",
         "A local numeric initializer is followed immediately by another numeric assignment to the same name.",
         """
         rule:
           kind: lexical_declaration
           pattern: let $NAME = $INITIAL;
           inside: {kind: statement_block}
           precedes:
             kind: expression_statement
             has: {pattern: $NAME = $NEXT}
         constraints:
           NAME: {kind: identifier}
           INITIAL: {kind: number}
           NEXT: {kind: number}
         """,
         fn("bonus", "", "let points = 1; points = 2; return points;"),
         "points = 2;", "points = points + 2;",
         "只比较同一块中紧邻的 let 声明和简单赋值。两次右值均为数值字面量，不推断跨语句或分支的读写。",
         focus="let points = 1;")

    for cwe, truth in ((570, "false"), (571, "true")):
        branch = f"if ({truth}) {{ return 2; }}"
        case(cwe, f"if-{truth}",
             f"An if condition consists of the literal {truth}.",
             f"""
             rule:
               kind: if_statement
               has:
                 field: condition
                 kind: parenthesized_expression
                 has: {{kind: '{truth}'}}
             """,
             fn("bonus", "active: boolean", branch + " return 0;"),
             truth, "active",
             f"只看条件直接写成 {truth} 的 if。需另查这是固定的课堂开关，还是遗漏了对参数的判断。",
             focus=branch)

    case(584, "finally-return",
         "A return statement is a direct child of a finally block.",
         """
         rule:
           kind: return_statement
           inside:
             kind: statement_block
             inside: {field: body, kind: finally_clause}
         """,
         fn("scale", "n: number", "try { n += 1; } finally { n *= 2; return n; }"),
         "return n; }", "} return n;",
         "只检查 finally 直接包含的返回。是否有待传播的异常或待完成的返回需结合 try 块判断。",
         focus="return n;")

    if language != "JavaScript":
        compare = fn("same", "left: Tile, right: Tile", "return left === right;", "boolean")
        case(595, "instance-identity",
             "A boolean function compares two parameters typed as the same preceding class by identity.",
             """
             rule:
               kind: function_declaration
               pattern: 'function $F($A: $TYPE, $B: $TYPE): boolean { return $A === $B; }'
               follows:
                 kind: class_declaration
                 has: {field: name, pattern: $TYPE}
             """,
             "class Tile { label: string = 'A'; }\n" + compare,
             "left === right", "left.label === right.label",
             "只识别两个形参类型同为前一个类名且函数只返回身份比较的写法。课堂按标签判等，实际接口也可能只关心是否为同一实例。",
             focus=compare)

        case(1024, "string-entry-number-comparison",
             "A one-string array initializer precedes a strict comparison of element zero with a number.",
             """
             rule:
               kind: binary_expression
               pattern: $CELLS[0] === $NUMBER
               inside:
                 kind: return_statement
                 follows:
                   kind: lexical_declaration
                   pattern: 'const $CELLS: (string | number)[] = [$TEXT];'
             constraints:
               CELLS: {kind: identifier}
               NUMBER: {kind: number}
               TEXT: {kind: string}
             """,
             fn("isThird", "", "const labels: (string | number)[] = ['3']; return labels[0] === 3;", "boolean"),
             "labels[0] === 3", "labels[0] === '3'",
             "联合类型允许数组存放两种类型。只看刚用单个字符串初始化后紧邻的第零项与数值字面量的严格比较，不推断其他数组内容。")

    case(783, "mixed-boolean-precedence",
         "An unparenthesized && forms the right operand of || in a return expression.",
         """
         rule:
           kind: binary_expression
           pattern: $A || $B && $C
           inside: {kind: return_statement}
         constraints:
           A: {kind: identifier}
           B: {kind: identifier}
           C: {kind: identifier}
         """,
         fn("visible", "circle: boolean, square: boolean, filled: boolean",
            "return circle || square && filled;", "boolean"),
         "circle || square && filled", "(circle || square) && filled",
         "课堂约定圆形和方形都必须已填色。无括号时 && 先结合，实际项目需先确认填色要求是否适用于两种形状。")


def _functions(case, fn, js):
    first = fn("width", "n: number", "return n + 1;")
    second = fn("height", "n: number", "return n + 1;")
    pattern = fn("$NAME", "$N: number", "return $RESULT;")
    case(1041, "duplicate-functions",
         "Adjacent single-parameter functions have the same parameter name and the same single return expression.",
         f"""
         rule:
           kind: function_declaration
           pattern: '{pattern}'
           precedes:
             kind: function_declaration
             pattern: '{pattern.replace("$NAME", "$OTHER")}'
         """,
         first + "\n" + second,
         second, second.replace("+ 1", "+ 2"),
         "只比较同层相邻且只有一条返回语句的单参函数，参数名也需相同。是否应抽取公共逻辑取决于两种计算是否会独立变化。",
         focus=first)

    stars = "let text = ''; for (let i = 0; i < count; i++) { text += '*'; } return text;"
    pieces = "let pieces = [];" if js else "let pieces: string[] = [];"
    case(1046, "loop-string-append",
         "A for loop body directly appends a string literal to an identifier using +=.",
         """
         rule:
           kind: augmented_assignment_expression
           pattern: $TARGET += $TEXT
           inside:
             kind: expression_statement
             inside:
               kind: statement_block
               inside: {field: body, kind: for_statement}
         constraints:
           TARGET: {kind: identifier}
           TEXT: {kind: string}
         """,
         fn("stars", "count: number", stars, "string"),
         stars, pieces + " for (let i = 0; i < count; i++) { pieces.push('*'); } return pieces.join('');",
         "只检查 for 块中直接用 += 追加字符串字面量的语句。需核对迭代次数与运行时优化，不推断具体的分配次数。",
         focus="text += '*'")

    case(1052, "repeated-fraction",
         "Two adjacent local let declarations use the same decimal fraction between zero and one.",
         r"""
         rule:
           kind: lexical_declaration
           pattern: let $A = $RATE;
           inside: {kind: statement_block}
           precedes:
             kind: lexical_declaration
             pattern: let $B = $RATE;
         constraints:
           A: {kind: identifier}
           B: {kind: identifier}
           RATE: {kind: number, regex: '^0\.[0-9]*[1-9][0-9]*$'}
         """,
         fn("padding", "", "let left = 0.25; let right = 0.25; return left + right;"),
         "let left = 0.25; let right = 0.25;", "const gap = 0.25; let left = gap; let right = gap;",
         "课堂阈值为相邻两条 let 初始化里出现同一写法的非零纯小数。左右间距是否应该共用常量还取决于需求。",
         focus="let left = 0.25;")

    rest = "...values" if js else "...values: number[]"
    if js:
        rest_rule = """
        rule:
          kind: rest_pattern
          has: {kind: identifier}
          inside:
            kind: formal_parameters
            inside: {kind: function_declaration}
        """
    else:
        rest_rule = """
        rule:
          kind: required_parameter
          all:
            - has: {field: pattern, kind: rest_pattern}
            - has:
                field: type
                kind: type_annotation
                has: {kind: array_type}
          inside:
            kind: formal_parameters
            inside: {kind: function_declaration}
        """
    case(1056, "rest-parameter",
         "A function declaration accepts a variable number of arguments using a rest parameter.",
         rest_rule,
         fn("count", "...values: number[]", "return values.length;"),
         rest, rest.removeprefix("..."),
         "只看函数声明中用 ... 收集实参的形参。传入多个数和传入单个数组的接口不同，是否需要支持可变实参数量由调用约定决定。")

    params = ", ".join(f"{name}: number" for name in "abcdefgh")
    signature = fn("total", params, "return a + b + c + d + e + f + g + h;")
    fixed = "kind: identifier" if js else "kind: required_parameter, has: {field: pattern, kind: identifier}"
    case(1064, "eight-parameters",
         "A function declares at least eight fixed parameters with simple names.",
         f"""
         rule:
           kind: formal_parameters
           inside: {{kind: function_declaration}}
           has:
             nthChild:
               position: 8
               ofRule: {{{fixed}}}
         """,
         signature, signature, fn("total", params.rsplit(", ", 1)[0], "return a + b + c + d + e + f + g;"),
         "课堂上限为 7 个普通形参。只统计直接以标识符声明的固定形参，排除剩余参数，未判断是否适合合并为对象。",
         focus=signature[signature.index("("):signature.index(")") + 1])

    case(1069, "empty-catch",
         "A catch clause has a body containing only braces and optional whitespace.",
         r"""
         rule:
           kind: catch_clause
           has:
             field: body
             kind: statement_block
             regex: '^\{\s*\}$'
         """,
         fn("rounded", "n: number, digits: number",
            "try { return n.toFixed(digits); } catch (err) {} return '0';", "string"),
         "catch (err) {} return '0';", "catch (err) { return '0'; }",
         "只检出既没有语句也没有注释的 catch 块。需核对舍入失败后返回默认文本是否已经满足接口约定。",
         focus="catch (err) {}")

    case(1071, "empty-if",
         "An if statement has an empty then block.",
         r"""
         rule:
           kind: if_statement
           has:
             field: consequence
             kind: statement_block
             regex: '^\{\s*\}$'
         """,
         fn("score", "active: boolean, n: number", "if (active) {} return n;"),
         "if (active) {}", "if (active) { n += 1; }",
         "仅识别不含语句或注释的 then 块，需确认是否刻意留空以及条件本身是否有副作用。")

    case(1077, "fraction-sum-equality",
         "A sum with a decimal fraction is compared to another decimal fraction using strict equality.",
         r"""
         rule:
           kind: binary_expression
           pattern: $X + $STEP === $GOAL
         constraints:
           X: {kind: identifier}
           STEP: {kind: number, regex: '^[0-9]+\.[0-9]*[1-9][0-9]*$'}
           GOAL: {kind: number, regex: '^[0-9]+\.[0-9]*[1-9][0-9]*$'}
         """,
         fn("close", "x: number", "return x + 0.1 === 0.3;", "boolean"),
         "x + 0.1 === 0.3", "Math.abs(x + 0.1 - 0.3) < 0.000001",
         "只检查标识符加小数后与小数的严格比较。课堂假设 x 为实数测量值且允许误差，实际需核对类型和容差。")

    loop = "for (let i = 0; i < count; i++) { score += i; i++; }"
    case(1095, "loop-index-update",
         "The same for index is incremented in the update clause and directly in the loop body.",
         """
         rule:
           kind: for_statement
           all:
             - has: {field: initializer, pattern: 'let $INDEX = 0;'}
             - has: {field: condition, pattern: '$INDEX < $LIMIT'}
             - has: {field: increment, pattern: '$INDEX++'}
             - has:
                 field: body
                 kind: statement_block
                 has:
                   kind: expression_statement
                   has: {pattern: '$INDEX++'}
         constraints:
           INDEX: {kind: identifier}
         """,
         fn("total", "count: number", f"let score = 0; {loop} return score;"),
         "score += i; i++;", "score += i;",
         "只检查从零开始、条件为小于且使用后置自增的 for。需核对循环体中是否刻意跳过索引，或存在遮蔽同名变量的声明。",
         focus=loop)

    case(1106, "repeated-cap",
         "An if block immediately returns the same multi-digit integer literal used as an upper limit.",
         """
         rule:
           kind: if_statement
           pattern: 'if ($N > $CAP) { return $CAP; }'
         constraints:
           N: {kind: identifier}
           CAP: {kind: number, regex: '^[1-9][0-9]+$'}
         """,
         fn("cap", "n: number", "if (n > 120) { return 120; } return n;"),
         "if (n > 120) { return 120; }", "const limit = 120; if (n > limit) { return limit; }",
         "课堂要求同一可变上限使用符号常量。只看比较和返回里直接重复的多位正整数，不判断它是否真的会随需求变化。")

    scope = fn("$F", "$ACTIVE: boolean", "const $VALUE = $NUM; if ($ACTIVE) { return $VALUE; } return 0;")
    source = fn("extra", "active: boolean", "const bonus = 3; if (active) { return bonus; } return 0;")
    case(1126, "branch-only-constant",
         "A local numeric constant in a three-statement function is used only inside its if block.",
         f"""
         rule:
           kind: function_declaration
           pattern: '{scope}'
         constraints:
           ACTIVE: {{kind: identifier}}
           VALUE: {{kind: identifier}}
           NUM: {{kind: number}}
         """,
         source, "const bonus = 3; if (active) { return bonus; }", "if (active) { const bonus = 3; return bonus; }",
         "限定为参数控制分支、局部常量只在该分支返回、末尾返回零的完整函数。初始化是数值字面量，无需推断移动副作用。",
         focus=source)


def _classes(case, fn, js):
    number = "" if js else ": number"
    array = "" if js else ": number[]"
    field_kind = "field_definition" if js else "public_field_definition"
    shared = f"class Lane {{ static pace{number} = 1; constructor() {{}} }}"
    case(1042, "constructible-static-field",
         "A class has a mutable numeric static field and an empty public no-argument constructor.",
         f"""
         rule:
           kind: class_declaration
           pattern: 'class $TYPE {{ static $FIELD{number} = $INITIAL; constructor() {{}} }}'
           inside: {{kind: program}}
         constraints:
           INITIAL: {{kind: number}}
         """,
         shared, "static pace", "pace",
         "只识别顶层类中一个可改写的静态数值字段和一个空的无参构造器。课堂假设默认公开的构造器能反复实例化，不统计实际创建次数。",
         focus=shared)

    fields = " ".join(f"{name}{array} = [];" for name in ("red", "orange", "yellow", "green", "blue", "violet"))
    case(1043, "six-array-fields",
         "A class has at least six instance fields initialized with array literals.",
         f"""
         rule:
           kind: class_body
           inside: {{kind: class_declaration}}
           has:
             nthChild:
               position: 6
               ofRule:
                 kind: {field_kind}
                 has: {{field: value, kind: array}}
                 not:
                   has: {{regex: '^static$'}}
         """,
         "class Palette { " + fields + " }", "violet", "static violet",
         "课堂上限为 5 个数组实例字段。只数在类体内直接使用数组字面量初始化的字段，不展开数组内容或继承字段。",
         focus="{ " + fields + " }")

    params = ", ".join(f"{name}: Die" for name in "abcdef")
    calls = " + ".join(f"{name}.dots()" for name in "abcdef")
    total = fn("total", params, "return " + calls + ";")
    receivers = ", ".join("$" + name + ": $TYPE" for name in "ABCDEF")
    reads = " + ".join("$" + name + ".$GET()" for name in "ABCDEF")
    pattern = fn("$TOTAL", receivers, "return " + reads + ";")
    case(1048, "six-parameter-receivers",
         "A function sums calls to the same no-argument method on each of six parameters in order.",
         f"""
         rule:
           kind: function_declaration
           pattern: '{pattern}'
         """,
         f"class Die {{ face{number} = 1; dots(){number} {{ return this.face; }} }}\n" + total,
         "f.dots()", "e.dots()",
         "课堂上限为 5 个外部对象，假设每个形参代表一个对象。仅核对接收者是否按 6 个形参的声明顺序出现，实参有可能指向同一实例。",
         focus=total)

    void = "" if js else ": void"
    counter = (f"class Counter {{ count{number} = 0; setCount(n{number}){void} "
               "{ this.count = Math.max(0, n); } }")
    private = counter.replace("count", "#count") if js else counter.replace("count:", "private count:")
    case(1061, "public-bounded-field",
         "A class exposes a writable numeric field also set through a method that clamps its input to zero or above.",
         f"""
         rule:
           kind: class_declaration
           pattern: |
             class $TYPE {{
               $FIELD{number} = 0;
               $SET($VALUE{number}){void} {{ this.$FIELD = Math.max(0, $VALUE); }}
             }}
         constraints:
           FIELD: {{kind: property_identifier}}
         """,
         counter, counter, private,
         "课堂约定计数只能通过限制下界的设值方法更新。检查与 this 字段同名的默认公开声明，需确认 Math 的绑定和实际封装要求。")

    shape = "" if js else ": Shape"
    base_type = "" if js else ": $BASE"
    factory = f"class Shape {{ preview(){shape} {{ return new Circle(); }} }}"
    case(1062, "construct-direct-subclass",
         "A method in a parent class directly constructs the child class declared immediately after it.",
         f"""
         rule:
           kind: class_declaration
           pattern: 'class $BASE {{ $MAKE(){base_type} {{ return new $CHILD(); }} }}'
           precedes:
             pattern: 'class $CHILD extends $BASE {{ $$$ }}'
         """,
         factory + "\nclass Circle extends Shape {}", "new Circle()", "new Shape()",
         "只检查相邻父子类中直接返回无参子类实例的单方法父类。假设简单类名唯一，不追踪别名、跨文件继承或工厂函数。",
         focus=factory)

    case(1063, "static-block-instance",
         "A variable declared directly in a class static block is initialized using new.",
         """
         rule:
           kind: new_expression
           inside:
             field: value
             kind: variable_declarator
             inside:
               kind: lexical_declaration
               inside:
                 kind: statement_block
                 inside: {field: body, kind: class_static_block}
         """,
         f"class Tile {{ size{number} = 1; }}\n"
         f"class Grid {{ static size{number} = 0; static {{ const tile = new Tile(); Grid.size = tile.size; }} }}",
         "static {", f"static prepare(){void} {{",
         "只看类的静态初始化块直接声明的局部变量。静态方法和静态字段初始化另计，是否需要提前构造取决于初始化约定。",
         focus="new Tile()")

    # Each link binds its parent name for the immediately preceding class.
    chain = ["rule:", "  kind: class_declaration", "  pattern: 'class $_ extends $P1 { $$$ }'"]
    for depth in range(1, 9):
        indent = "  " * depth
        parent = f" extends $P{depth + 1}" if depth < 8 else ""
        chain.extend((indent + "follows:", indent + f"  pattern: 'class $P{depth}{parent} {{ $$$ }}'"))
    levels = [f"class Level0 {{ score{number} = 0; }}"]
    levels.extend(f"class Level{i} extends Level{i - 1} {{}}" for i in range(1, 9))
    case(1074, "eight-ancestors",
         "Eight consecutive extends clauses link this class to eight preceding ancestors.",
         "\n".join(chain),
         "\n".join(levels), "extends Level7", "extends Level6",
         "课堂上限为 7 个显式祖先。只沿相邻类的简单名称逐层核对 8 条直接继承关系，根类没有显式父类，不跨文件追踪。",
         focus=levels[-1])

    root = f"class Shape {{ area{number} = 0; }}"
    names = "Line Arc Circle Oval Triangle Rectangle Diamond Pentagon Hexagon Star Square".split()
    subclasses = "\n".join(f"class {name} extends Shape {{}}" for name in names)
    case(1086, "eleven-subclasses",
         "At least eleven top-level class declarations in the file directly extend the same named class.",
         """
         rule:
           kind: class_declaration
           all:
             - has: {field: name, pattern: $BASE}
             - inside:
                 kind: program
                 has:
                   nthChild:
                     position: 11
                     ofRule:
                       kind: class_declaration
                       pattern: 'class $_ extends $BASE { $$$ }'
         """,
         root + "\n" + subclasses, "Square extends Shape", "Square extends Rectangle",
         "课堂上限为 10 个直接子类。假设类名唯一，仅统计同文件内顶层类以简单名称直接声明的继承，不计间接子类。",
         focus=root)

    reader = f"read(){number} {{ const dot = new Dot(); return dot.x; }}"
    case(1090, "adjacent-field-read",
         "A method instantiates the preceding class and directly returns a field declared by that class.",
         f"""
         rule:
           kind: method_definition
           pattern:
             context: 'class Example {{ $READ(){number} {{ const $OBJ = new $TYPE(); return $OBJ.$FIELD; }} }}'
             selector: method_definition
           inside:
             kind: class_body
             inside:
               kind: class_declaration
               follows:
                 pattern: 'class $TYPE {{ $FIELD{number} = $INIT; $$$ }}'
         constraints:
           INIT: {{kind: number}}
         """,
         f"class Dot {{ x{number} = 0; position(){number} {{ return this.x; }} }}\nclass View {{ {reader} }}",
         "return dot.x;", "return dot.position();",
         "只检查前一个类首字段和后一个类方法中新建实例的字段名。假设类名唯一且字段可读，是否应改由方法访问需核对接口约定。",
         focus=reader)

    # A page, row and column locate a pixel. The fourth dimension is redundant here.
    pixels = "pixels = [[[[0, 1], [1, 0]]]]" if js else "pixels: number[][][][] = [[[[0, 1], [1, 0]]]]"
    flat = "pixels = [[[0, 1], [1, 0]]]" if js else "pixels: number[][][] = [[[0, 1], [1, 0]]]"
    if js:
        layers = """
        rule:
          kind: field_definition
          has:
            field: value
            kind: array
            has:
              kind: array
              has:
                kind: array
                has: {kind: array}
        """
    else:
        layers = """
        rule:
          kind: public_field_definition
          has:
            field: type
            kind: type_annotation
            has:
              kind: array_type
              has:
                kind: array_type
                has:
                  kind: array_type
                  has: {kind: array_type}
        """
    evidence = "array literals in a field initializer" if js else "array types in a field declaration"
    boundary = "只看字段初始化中直接逐层嵌套的数组字面量。" if js else "只看字段类型中连续嵌套的 []，不展开类型别名。"
    case(1093, "four-array-layers",
         f"The classroom limit of three layers is exceeded by four nested {evidence}.",
         layers,
         "class Album { " + pixels + "; }", pixels, flat,
         "课堂相册以页、行、列定位像素，最多需要 3 层数组。" + boundary + "其他模型可能确实需要更多维度。")


def _conventions(case, fn, js):
    case(546, "open-comment",
         "A line comment in a function starts with TODO or FIXME and a short note.",
         r"""
         rule:
           kind: comment
           regex: '^//[ \t]*(?:TODO|FIXME)\b[ \t:.-]*[A-Za-z0-9_]'
           inside:
             kind: statement_block
             inside: {field: body, kind: function_declaration}
         """,
         fn("rows", "n: number", "// FIXME: check partial rows\n  return n;"),
         "// FIXME: check partial rows", "// Check the TODO list for more examples.",
         "只检查直接位于函数体里的行注释，标记后须有文字。待办也可能只提醒补充文档，不能据此认定程序有错。")

    case(1078, "mixed-if-braces",
         "The classroom style requires braces on both branches when an unbraced return is paired with an else block.",
         """
         rule:
           kind: if_statement
           all:
             - has: {field: consequence, kind: return_statement}
             - has:
                 field: alternative
                 kind: else_clause
                 has: {kind: statement_block}
         """,
         fn("award", "first: boolean", "if (first) return 2; else { return 1; }"),
         "if (first) return 2; else { return 1; }", "if (first) { return 2; } else { return 1; }",
         "课堂要求两边都用花括号。只看前支为无花括号的 return、后支为代码块的情形，实际风格由项目决定。")

    number = "" if js else ": number"
    scale = "\n".join([
        "class Scale {",
        f"  factor{number} = 1;",
        f"  constructor(n{number}) {{",
        "    this.factor = n;",
        "  }",
        f"  apply(x{number}){number} {{",
        "    return this.factor * x;",
        "  }",
        f"  twice(x{number}){number} {{",
        "    const value = this.apply(x);",
        "    return value + value;",
        "  }",
        "}",
    ])
    case(1080, "long-top-level-class",
         "A top-level class starts with thirteen nonblank lines, exceeding the classroom file limit of twelve.",
         r"""
         rule:
           kind: class_declaration
           inside: {kind: program}
           regex: '^(?:[ \t]*[^ \t\r\n][^\r\n]*\r?\n){12}[ \t]*[^ \t\r\n]'
           not:
             has:
               stopBy: end
               any:
                 - kind: comment
                 - kind: template_string
                 - kind: string
         """,
         scale, "const value = this.apply(x);\n    return value + value;", "return 2 * this.apply(x);",
         "课堂文件上限为 12 行。只用不含注释、字符串或模板字符串的顶层类开头连续 13 个非空物理行作下界，花括号单独算一行，不合计多个声明。",
         focus=scale)

    case(1085, "commented-assignments",
         "A function-body block comment contains at least three apparent integer assignments and nothing else.",
         r"""
         rule:
           kind: comment
           regex: '^/\*(?:\s*[A-Za-z_][A-Za-z_0-9]*\s*=\s*(?:0|[1-9][0-9]*)\s*;){3,}\s*\*/$'
           inside:
             kind: statement_block
             inside: {field: body, kind: function_declaration}
         """,
         fn("mix", "a: number, b: number, c: number", "/* a = 1; b = 2; c = 3; */ return a + b + c;"),
         "/* a = 1; b = 2; c = 3; */", "/* a = 1; b = 2; */",
         "课堂阈值是函数体直接包含的一个块注释里有至少 3 条整数字面量赋值。只核对文本形式，需区分停用代码和讲解用的示例。")

    params = fn("pair", "$FIRST: number, $SECOND: number", "return 0;")
    subtotal = fn("subtotal", "unitCost: number, tax_rate: number", "return unitCost * (1 + tax_rate);")
    case(1099, "mixed-parameter-names",
         "A two-parameter function mixes lower camel case and lower snake case within the same signature.",
         f"""
         rule:
           kind: formal_parameters
           inside: {{kind: function_declaration}}
           pattern:
             context: '{params}'
             selector: formal_parameters
         constraints:
           FIRST: {{kind: identifier, regex: '^[a-z]+(?:[A-Z][a-z]+)+$'}}
           SECOND: {{kind: identifier, regex: '^[a-z]+(?:_[a-z]+)+$'}}
         """,
         subtotal, subtotal, subtotal.replace("tax_rate", "taxRate"),
         "课堂约定同一函数的两个参数使用同一种命名风格。仅识别 ASCII 小驼峰后接小写下划线式，外部接口约定需另查。",
         focus=f"(unitCost{number}, tax_rate{number})")

    case(1113, "line-comment-spacing",
         "A function-body line comment begins with // immediately followed by an ASCII letter.",
         """
         rule:
           kind: comment
           regex: '^//[A-Za-z]'
           inside:
             kind: statement_block
             inside: {field: body, kind: function_declaration}
         """,
         fn("twice", "n: number", "//Double the count.\n  return n + n;"),
         "//Double the count.", "// Double the count.",
         "课堂约定 // 后留空格。只检查直接位于函数体中的行注释，特殊工具指令是否例外由项目决定。")

    case(1114, "if-spacing",
         "The classroom style requires whitespace between if and its opening parenthesis.",
         r"""
         rule:
           kind: if_statement
           regex: '^if\('
         """,
         fn("clamp", "n: number", "if(n < 0) { return 0; } return n;"),
         "if(n < 0) { return 0; }", "if (n < 0) { return 0; }",
         "只看 if 与左括号紧邻的写法，空格数量或换行风格由项目另行约定。")

    exported = f"export class Cell {{ rank{number} = 0; }}"
    case(1115, "class-prologue",
         "The classroom style requires a documentation header before a top-level exported class.",
         r"""
         rule:
           kind: export_statement
           inside: {kind: program}
           has: {kind: class_declaration}
           not:
             follows:
               kind: comment
               regex: '^/\*\*\s'
         """,
         "/* A grid cell. */\n" + exported, "/* A grid cell. */", "/** A grid cell. */",
         "课堂要求直接导出的顶层类前一个同级节点为以 /** 和空白开头的文档注释。只查位置和格式，不评价内容。",
         focus=exported)

    public_fn = "export " + fn("roundUp", "n: number", "return Math.ceil(n);")
    param = "kind: identifier" if js else "kind: required_parameter, has: {field: pattern, kind: identifier}"
    case(1117, "undocumented-export",
         "An exported function with a named parameter has no preceding documentation block.",
         rf"""
         rule:
           kind: export_statement
           has:
             kind: function_declaration
             has:
               field: parameters
               has: {{{param}}}
           not:
             follows:
               kind: comment
               regex: '^/\*\*\s'
         """,
         public_fn, public_fn, "/** Return the smallest integer greater than or equal to n. */\n" + public_fn,
         "课堂要求带参的导出函数紧邻说明行为的文档块。规则只查头注释是否存在，签名是否自明、说明是否准确仍需人工确认。")


def _metrics(case, fn):
    decisions = " ".join(f"if (n >= {threshold}) {{ points++; }}" for threshold in (10, 20, 30, 40))
    score = fn("score", "n: number", f"let points = 0; {decisions} return points;")
    case(1121, "direct-decisions",
         "Four direct if statements give a classroom cyclomatic complexity lower bound of five.",
         """
         rule:
           kind: function_declaration
           has:
             field: body
             kind: statement_block
             has:
               kind: if_statement
               nthChild:
                 position: 4
                 ofRule: {kind: if_statement}
         """,
         score, "if (n >= 40) { points++; } ", "",
         "课堂上限为 4。按入口基数 1、每个直接 if 加 1 计算下界，忽略嵌套、短路、循环和异常边，未构建完整控制流图。",
         focus=score)

    expression = " + ".join(["x"] * 11)
    case(1122, "addition-volume",
         "Ten additions in the return expression give a classroom Halstead volume lower bound of 21.",
         """
         rule:
           kind: binary_expression
           pattern: $A + $B + $C + $D + $E + $F + $G + $H + $I + $J + $K
           inside: {kind: return_statement}
         """,
         fn("repeat", "x: number", "return " + expression + ";"),
         expression, expression.removesuffix(" + x"),
         "课堂上限为返回表达式的 Halstead 体积 20。10 个加号和至少 11 个操作数，至少两种词元，给出 N log2(n) ≥ 21 的下界，不度量其他结构。")

    nested = "if (a) { if (b) { if (c) { if (d) { return 1; } } } }"
    case(1124, "four-nested-ifs",
         "Four if statements are nested directly inside successive then blocks.",
         """
         rule:
           kind: if_statement
           pattern: 'if ($A) { if ($B) { if ($C) { if ($D) { $$$BODY } } } }'
         """,
         fn("eligible", "a: boolean, b: boolean, c: boolean, d: boolean", nested + " return 0;"),
         nested, "if (a) { if (b) { if (c && d) { return 1; } } }",
         "课堂上限为 3 层。只数连续直接嵌套的 then 块，不把短路运算、循环或其他分支当作额外层次。")
