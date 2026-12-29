"""Go and Rust classroom examples supplementing syntax/go-rust.yml."""


def emit(add):
    for language in ("Go", "Rust"):
        _language(add, language)


def _language(add, language):
    go = language == "Go"
    prefix = "package lesson\n" if go else ""

    def case(cwe, slug, message, rule, source, before, after, boundary, *, focus=None):
        if source.count(before) != 1:
            raise ValueError(f"ambiguous change in {language} {slug}")
        add(language, cwe, slug, message, rule, prefix + source, prefix + source.replace(before, after),
            focus or before, boundary)

    if go:
        _go(case)
    else:
        _rust(case)
    _expressions(case, go)
    _conventions(case, go)


def _go(case):
    case(561, "second-return",
         "A return statement directly follows another return in the same statement list.",
         """
         rule:
           kind: return_statement
           follows:
             any:
               - kind: return_statement
               - regex: '^;$'
                 follows: {kind: return_statement}
           inside: {kind: statement_list}
         """,
         "func points(first bool) int {\n    return 3\n    return 1\n}",
         "return 3", "if first { return 3 }",
         "只看以换行或分号分隔的两条相邻 return，中间不含标签或注释。执行第一条后无法继续到达第二条。",
         focus="return 1")

    case(571, "true-disjunction",
         "A disjunction starts with true and has a bare identifier on the right.",
         r"""
         rule:
           kind: binary_expression
           all:
             - has: {field: left, kind: 'true'}
             - has: {field: operator, regex: '^\|\|$'}
             - has: {field: right, kind: identifier}
         """,
         "func visible(ready bool) bool { return true || ready }",
         "true || ready", "false || ready",
         "只看左侧为 true、右侧为单个名字的短路或。需核实预声明的 true 在当前作用域内未被遮蔽。")

    case(1041, "duplicate-functions",
         "Adjacent int functions use the same parameter name and return the same expression.",
         """
         utils:
           single-return:
             pattern:
               context: 'func $_($ARG int) int { return $VALUE }'
               selector: function_declaration
               strictness: cst
         rule:
           matches: single-return
           precedes: {matches: single-return}
         constraints:
           ARG: {kind: identifier}
         """,
         "func width(n int) int { return n / 2 }\nfunc height(n int) int { return n / 2 }",
         "height(n int) int { return n / 2 }", "height(n int) int { return n / 3 }",
         "只看相邻的单参数函数，要求形参同名且函数体只有相同的返回表达式。两种计算是否应一起变化需另行判断。",
         focus="func width(n int) int { return n / 2 }")

    case(1043, "six-slice-fields",
         "A struct exceeds the classroom limit of five separate slice field declarations.",
         """
         rule:
           kind: field_declaration_list
           inside: {kind: struct_type}
           has:
             kind: field_declaration
             nthChild:
               position: 6
               ofRule:
                 kind: field_declaration
                 has: {field: type, kind: slice_type}
         """,
         "type levels struct { a []int; b []int; c []int; d []int; e []int; f []int }",
         "f []int", "f int",
         "课堂上限是五条显式切片字段声明。同一声明有多个名字也只计一次，类型别名不展开。",
         focus="{ a []int; b []int; c []int; d []int; e []int; f []int }")

    case(1064, "eight-parameter-declarations",
         "A named function has at least eight ordinary parameter declarations.",
         """
         rule:
           kind: parameter_list
           inside: {field: parameters, kind: function_declaration}
           has:
             kind: parameter_declaration
             nthChild:
               position: 8
               ofRule: {kind: parameter_declaration}
         """,
         "func row(a int, b int, c int, d int, e int, f int, g int, h int) int { return a }",
         ", h int", "",
         "课堂上限是七个参数。分组声明 a, b int 只计一条，故此计数是下界。排除方法、返回值列表及可变参数。",
         focus="(a int, b int, c int, d int, e int, f int, g int, h int)")

    case(1075, "direct-goto",
         "A goto statement appears directly in a named function body.",
         """
         rule:
           kind: goto_statement
           inside:
             kind: statement_list
             inside:
               kind: block
               inside: {field: body, kind: function_declaration}
         """,
         "func score(n int) int { goto done; done: return n }",
         "goto done; done: ", "",
         "只看函数体最外层的 goto。嵌套分支与循环内的跳转不计，是否有必要保留标签需另行确认。",
         focus="goto done")

    case(1077, "decimal-equality",
         "An equality test has an explicit decimal fraction on its right.",
         r"""
         rule:
           kind: binary_expression
           all:
             - has: {field: operator, regex: '^==$'}
             - has: {field: right, kind: float_literal, regex: '^[0-9]+\.[0-9]+$'}
         """,
         "func near(x float64) bool { return x + 0.1 == 0.3 }",
         "x + 0.1 == 0.3", "x + 0.1 > 0.299 && x + 0.1 < 0.301",
         "只检查右侧有十进制小数字面量的相等比较。Go 常量可保持精确，需另查左侧运算的实际类型及允许的误差。")

    case(1119, "three-guarded-gotos",
         "Three direct if statements with goto in their then blocks exceed the classroom limit of two.",
         """
         rule:
           kind: statement_list
           inside:
             kind: block
             inside: {field: body, kind: function_declaration}
           has:
             kind: if_statement
             nthChild:
               position: 3
               ofRule:
                 kind: if_statement
                 has:
                   field: consequence
                   kind: block
                   has:
                     kind: statement_list
                     has: {kind: goto_statement}
         """,
         "func count(a, b, c bool) int { if a { goto done }; if b { goto done }; "
         "if c { goto done }; return 1; done: return 0 }",
         "if c { goto done }", "if c { return 0 }",
         "课堂上限为两条含直接 goto 的顶层 if。同一分支内的多条跳转只计一次，未统计更深层的分支。",
         focus="if a { goto done }; if b { goto done }; if c { goto done }; return 1; done: return 0")

    case(1124, "four-nested-ifs",
         "Four nested if statements exceed the classroom limit of three levels.",
         """
         rule:
           pattern:
             context: 'func example() { if $A { if $B { if $C { if $D { $$$BODY } } } } }'
             selector: if_statement
         """,
         "func bonus(a, b, c, d bool) int { if a { if b { if c { if d { return 1 } } } }; return 0 }",
         "if c { if d { return 1 } }", "if c && d { return 1 }",
         "只沿连续的 if 主分支计算四层嵌套。课堂上限是三层，循环和 switch 造成的其他嵌套不计。",
         focus="if a { if b { if c { if d { return 1 } } } }")


def _rust(case):
    case(561, "tail-after-return",
         "A function body ends with an integer expression immediately after a return statement.",
         """
         rule:
           kind: integer_literal
           follows:
             kind: expression_statement
             has: {kind: return_expression}
           inside:
             kind: block
             inside: {field: body, kind: function_item}
         """,
         "fn points(first: bool) -> i32 { return 3; 1 }",
         "return 3;", "if first { return 3; }",
         "只检查直接位于函数体末尾、紧随 return 语句的整数字面量。条件块里的提前返回仍可让其余路径到达尾表达式。",
         focus="1")

    case(563, "overwritten-initializer",
         "A mutable local initialized with an integer is immediately assigned another integer.",
         """
         rule:
           kind: let_declaration
           pattern: let mut $NAME = $FIRST;
           precedes:
             kind: expression_statement
             has:
               kind: assignment_expression
               pattern: $NAME = $SECOND
         constraints:
           NAME: {kind: identifier}
           FIRST: {kind: integer_literal}
           SECOND: {kind: integer_literal}
         """,
         "fn points() -> i32 { let mut n = 1; n = 2; n }",
         "n = 2;", "n = n + 2;",
         "只看单名 let mut 后立即用整数字面量覆盖的写法。右侧读取原值或中间有其他语句时不匹配。",
         focus="let mut n = 1;")

    case(570, "false-conjunction",
         "A conjunction starts with false and has a bare identifier on the right.",
         """
         rule:
           kind: binary_expression
           all:
             - has: {field: left, kind: boolean_literal, regex: '^false$'}
             - has: {field: operator, regex: '^&&$'}
             - has: {field: right, kind: identifier}
         """,
         "fn visible(ready: bool) -> bool { false && ready }",
         "false && ready", "true && ready",
         "只检查左侧为 false、右侧为单个名字的短路与。右侧不会被求值，需确认条件是否有意停用。")

    case(1095, "while-decrement",
         "A while loop tests an identifier against zero and subtracts one from it in the body.",
         """
         rule:
           pattern:
             context: 'while $N > 0 { $N -= 1; }'
             selector: while_expression
             strictness: cst
         constraints:
           N: {kind: identifier}
         """,
         "fn remaining(mut n: i32) -> i32 { while n > 0 { n -= 1; } n }",
         "while n > 0 { n -= 1; }", "for _ in 0..n { n -= 1; }",
         "只看 while 每轮检查的名字与减一目标同名的单语句循环。倒计时常属有意设计，反例的区间在进入循环时已确定。")

    case(1121, "four-decisions",
         "Four direct if statements give a classroom cyclomatic complexity lower bound of five.",
         """
         rule:
           kind: block
           inside: {field: body, kind: function_item}
           has:
             kind: expression_statement
             nthChild:
               position: 4
               ofRule:
                 kind: expression_statement
                 has: {kind: if_expression}
         """,
         "fn count(a: bool, b: bool, c: bool, d: bool) -> u8 "
         "{ let mut n = 0; if a { n += 1; } if b { n += 1; } if c { n += 1; } if d { n += 1; } n }",
         "if d { n += 1; } ", "",
         "按入口一加四个直接用作语句的 if 计算，超过课堂上限四。未计入尾表达式、嵌套分支与短路运算。",
         focus="{ let mut n = 0; if a { n += 1; } if b { n += 1; } if c { n += 1; } if d { n += 1; } n }")

    case(1126, "branch-local",
         "A function initializes an integer local used only as the value of one if branch.",
         """
         rule:
           kind: block
           inside: {field: body, kind: function_item}
           pattern:
             context: 'fn example() -> i32 { let $N = $VALUE; if $FLAG { $N } else { $OTHER } }'
             selector: block
             strictness: cst
         constraints:
           N: {kind: identifier}
           VALUE: {kind: integer_literal}
           FLAG: {kind: identifier, not: {pattern: $N}}
           OTHER: {kind: integer_literal}
         """,
         "fn bonus(active: bool) -> i32 { let extra = 2; if active { extra } else { 0 } }",
         "let extra = 2; if active { extra }", "if active { let extra = 2; extra }",
         "只看一条整数绑定和一个 if 尾表达式，条件为另一个名字，另一分支为整数字面量。不推断更大作用域中的使用位置。",
         focus="{ let extra = 2; if active { extra } else { 0 } }")


def _expressions(case, go):
    # In Go shifts bind more tightly than addition. In Rust addition binds first.
    case(783, "addition-and-shift",
         "An unparenthesized left shift is the right operand of addition." if go else
         "An unparenthesized addition is the left operand of a left shift.",
         """
         rule:
           kind: binary_expression
           pattern: $X + $Y << 1
         constraints:
           X: {kind: identifier}
           Y: {kind: identifier}
         """,
         "func scale(x, y uint) uint { return x + y << 1 }" if go else
         "fn scale(x: u16, y: u16) -> u16 { x + y << 1 }",
         "x + y << 1", "x + (y << 1)" if go else "(x + y) << 1",
         "Go 在这里先左移 y，再与 x 相加。只看两个名字和固定位数 1，缺少括号本身无法证明分组有误。" if go else
         "Rust 在这里先将 x 和 y 相加，再将结果左移。只看两个名字和固定位数 1，是否符合意图需要核实。")

    if go:
        total = ("func total(a, b, c, d, e, f tile) int { "
                 "return a.size() + b.size() + c.size() + d.size() + e.size() + f.size() }")
        definitions = "type tile struct { n int }\nfunc (t tile) size() int { return t.n }\n"
        signature = "func $FN($A, $B, $C, $D, $E, $F $TYPE) int"
    else:
        total = ("fn total(a: Tile, b: Tile, c: Tile, d: Tile, e: Tile, f: Tile) -> i32 { "
                 "a.size() + b.size() + c.size() + d.size() + e.size() + f.size() }")
        definitions = "struct Tile { n: i32 }\nimpl Tile { fn size(&self) -> i32 { self.n } }\n"
        signature = "fn $FN($A: $TYPE, $B: $TYPE, $C: $TYPE, $D: $TYPE, $E: $TYPE, $F: $TYPE) -> i32"
    case(1048, "six-parameter-receivers",
         "A function adds the results of the same no-argument method on six parameters in order.",
         f"""
         rule:
           pattern:
             context: |
               {signature} {{
                 {"return " if go else ""}$A.$GET() + $B.$GET() + $C.$GET() + $D.$GET() + $E.$GET() + $F.$GET()
               }}
             selector: {"function_declaration" if go else "function_item"}
             strictness: cst
         constraints:
           TYPE: {{kind: type_identifier}}
         """,
         definitions + total, "f.size()", "f.n",
         "课堂上限为五个接收者。要求六个同类型形参按顺序各调用一次同名方法，无法据此断定运行时有六个不同对象。",
         focus=total)

    init = "x, y := 0.25, 0.25" if go else "let (x, y) = (0.25, 0.25);"
    case(1052, "repeated-fraction",
         "Two locals in one declaration are initialized to the same nonzero decimal fraction.",
         rf"""
         rule:
           kind: {"short_var_declaration" if go else "let_declaration"}
           pattern: {"$X, $Y := $RATE, $RATE" if go else "let ($X, $Y) = ($RATE, $RATE);"}
         constraints:
           X: {{kind: identifier}}
           Y: {{kind: identifier}}
           RATE: {{kind: float_literal, regex: '^0\.[0-9]*[1-9][0-9]*$'}}
         """,
         f"func rate() float64 {{ {init}; return x + y }}" if go else
         f"fn rate() -> f64 {{ {init} x + y }}",
         "0.25, 0.25", "0.25, 0.75",
         "只看同一声明内重复的正小数，要求两处拼写相同且数值小于一。是否应提取为同一个常量需核对其含义。",
         focus=init)

    cap = "if n > 240 { return 240 }" if go else "if n > 240 { return 240; }"
    pattern = "if $N > $LIMIT { return $LIMIT }" if go else "if $N > $LIMIT { return $LIMIT; }"
    # Go captures the return value as an expression_list, so check its complete spelling.
    case(1106, "literal-cap",
         "An if compares a name with a multi-digit integer and returns the same literal.",
         f"""
         rule:
           pattern:
             context: '{pattern}'
             selector: {"if_statement" if go else "if_expression"}
             strictness: cst
         constraints:
           N: {{kind: identifier}}
           LIMIT: {{regex: '^[1-9][0-9]+$'}}
         """,
         f"func score(n int) int {{ {cap}; return n }}" if go else
         f"fn score(n: i32) -> i32 {{ {cap} n }}",
         cap, ("const limit = 240; " if go else "const LIMIT: i32 = 240; ") +
         cap.replace("240", "limit" if go else "LIMIT"),
         "只看条件上限与返回值重复的多位正整数字面量。需判断该上限会否随业务调整，再决定是否命名。")

    chain = " + ".join(["x"] * 11)
    case(1122, "addition-volume",
         "Ten additions in a returned expression give a classroom Halstead volume lower bound of 21.",
         f"""
         rule:
           kind: binary_expression
           pattern: $A + $B + $C + $D + $E + $F + $G + $H + $I + $J + $K
           inside:
             kind: {"expression_list" if go else "return_expression"}
             {"inside: {kind: return_statement}" if go else ""}
         """,
         f"func repeat(x int) int {{ return {chain} }}" if go else
         f"fn repeat(x: i32) -> i32 {{ return {chain}; }}",
         chain, chain.removesuffix(" + x"),
         "只看显式返回的连续加法。十个加号与至少十一个操作数给出 N log₂(n) ≥ 21，超过课堂上限 20。未计算整个函数的体积。")


def _conventions(case, go):
    function = "function_declaration" if go else "function_item"
    line = "comment" if go else "line_comment"
    block = "comment" if go else "block_comment"
    opening = "func score(n int) int" if go else "fn score(n: i32) -> i32"
    mutating = opening if go else "fn score(mut n: i32) -> i32"
    end = "" if go else ";"
    result = "return n" if go else "n"

    def with_comment(text):
        return f"{opening} {{\n    {text}\n    {result}\n}}"

    case(546, "open-comment",
         "A line comment directly in a function block starts with TODO or FIXME and some text.",
         rf"""
         rule:
           kind: {line}
           regex: '^//[ \t]*(?:FIXME|TODO)\b[ \t:.-]*[A-Za-z0-9_]'
           inside:
             kind: block
             inside: {{field: body, kind: {function}}}
         """,
         with_comment("// TODO: review scoring"),
         "// TODO: review scoring", "// The TODO list covers scoring",
         "仅识别函数块直接子节点中的行首待办标记。注释可能只是提醒，内容是否仍有效需核实。")

    mixed = f"{{\n\tn += 1{end}\n    n += 2{end}\n    {result}\n}}"
    case(1078, "mixed-indentation",
         "The first two assignment lines of a function use a tab and four spaces for the same level.",
         rf"""
         rule:
           kind: block
           inside: {{field: body, kind: {function}}}
           regex: '^\{{\r?\n\t[a-zA-Z_]\w* \+= [0-9]+;?\r?\n    [a-zA-Z_]\w* \+= [0-9]+;?\r?\n'
         """,
         f"{mutating} {mixed}",
         "\tn += 1", "    n += 1",
         "课堂约定同层缩进一致。只看函数开头的两行简单加法赋值，第一行用一个制表符，第二行用四个空格。",
         focus=mixed)

    # Count enough lines in a single function to exceed the limit for the entire file.
    lines = [f"    n += {i}{end}\n" for i in range(1, 11)]
    long_function = f"{mutating} {{\n{''.join(lines)}    {result}\n}}"
    # The Go package clause takes one of the twelve lines in the shorter example.
    extra_lines = "".join(lines[8:] if go else lines[9:])
    case(1080, "long-function-in-file",
         "One top-level function starts with 13 nonblank code lines, exceeding the classroom file limit of 12.",
         rf"""
         rule:
           kind: {function}
           inside: {{kind: source_file}}
           regex: '^(?:[ \t]*[^ \t\r\n][^\r\n]*\r?\n){{12}}[ \t]*[^ \t\r\n]'
           not:
             has:
               stopBy: end
               any:
                 - kind: {line}
                 - kind: {"interpreted_string_literal" if go else "block_comment"}
                 - kind: raw_string_literal
                 {"- kind: string_literal" if not go else ""}
         """,
         long_function, extra_lines, "",
         "课堂文件上限是十二行。仅用一个顶层函数开头连续十三个非空行作下界，排除含注释或字符串的函数，不统计分散的代码行。",
         focus=long_function)

    case(1085, "commented-assignments",
         "A function-body comment contains at least three apparent integer assignments.",
         rf"""
         rule:
           kind: {block}
           regex: '^/\*(?:\s*[A-Za-z_][A-Za-z_0-9]*\s*=\s*(?:0|[1-9][0-9]*)\s*;){{3,}}\s*\*/$'
           inside:
             kind: block
             inside: {{field: body, kind: {function}}}
         """,
         with_comment("/* n = 1; n = 2; n = 3; */"),
         "/* n = 1; n = 2; n = 3; */", "/* n = 1; n = 2; */",
         "课堂上限是两条疑似被注释的赋值。只看函数块直接包含的单个块注释，示例说明也可能有同样的形式。")

    case(1113, "line-comment-spacing",
         "The classroom convention requires a space before the first letter of an ordinary line comment.",
         f"""
         rule:
           kind: {line}
           regex: '^//[A-Za-z]+ '
           inside:
             kind: block
             inside: {{field: body, kind: {function}}}
         """,
         with_comment("//Keep the score"),
         "//Keep the score", "// Keep the score",
         "只检查函数体内以双斜线紧接英文字母单词和空格开头的行注释。单词后紧跟冒号的指令、文档标记不在此例中。")

    branch = "if(n > 0) { return n }" if go else "if(n > 0) { return n; }"
    case(1114, "if-spacing",
         "The classroom convention requires whitespace between if and an opening parenthesis.",
         rf"""
         rule:
           kind: {"if_statement" if go else "if_expression"}
           regex: '^if\('
         """,
         f"{opening} {{ {branch}; return 0 }}" if go else f"{opening} {{ {branch} 0 }}",
         "if(", "if (",
         "只检查 if 与左括号之间的空格约定。两种语言均允许不加括号的条件，规则不要求额外添加括号。",
         focus=branch)

    declaration = "type Point struct { x int }" if go else "pub struct Point { x: i32 }"
    case(1115, "struct-prologue",
         "A public top-level struct lacks the classroom header immediately before its declaration.",
         """
         rule:
           kind: type_declaration
           inside: {kind: source_file}
           has:
             kind: type_spec
             all:
               - has: {field: name, regex: '^[A-Z]'}
               - has: {field: type, kind: struct_type}
           not:
             follows: {kind: comment, regex: '^// [A-Z]'}
         """ if go else """
         rule:
           kind: struct_item
           inside: {kind: source_file}
           has: {kind: visibility_modifier, regex: '^pub$'}
           not:
             follows: {kind: line_comment, regex: '^/// '}
         """,
         declaration, declaration, ("// " if go else "/// ") + "Point holds one coordinate.\n" + declaration,
         "只检查顶层结构体声明中以 ASCII 大写字母起名的类型，约定前一节点以 //、空格和大写字母开头，不核对名称。" if go else
         "只检查顶层 pub 结构体，约定前一节点以 /// 和空格开头。属性、块文档及宏生成的文档不在此约定内。")

    public = "func Score(n int) int { return n }" if go else "pub fn score(n: i32) -> i32 { n }"
    case(1117, "undocumented-function",
         "A public function with a parameter lacks an immediately preceding line of documentation.",
         """
         rule:
           kind: function_declaration
           all:
             - has: {field: name, regex: '^[A-Z]'}
             - has:
                 field: parameters
                 has: {kind: parameter_declaration}
             - not:
                 follows: {kind: comment, regex: '^// [A-Za-z]'}
         """ if go else """
         rule:
           kind: function_item
           inside: {kind: source_file}
           all:
             - has: {kind: visibility_modifier, regex: '^pub$'}
             - has:
                 field: parameters
                 has: {kind: parameter}
             - not:
                 follows: {kind: line_comment, regex: '^/// '}
         """,
         public, public,
         ("// Score returns n unchanged.\n" if go else "/// Returns n unchanged.\n") + public,
         "仅检查 ASCII 大写字母起名且有普通参数的函数，要求紧邻的 // 注释以空格和英文字母开头。是否充分说明行为需人工判断。" if go else
         "仅检查顶层带普通参数的 pub 函数，要求紧邻的 /// 行文档。未解析属性文档，也未评估行为说明是否充分。")
