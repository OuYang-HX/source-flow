"""Class relationships and data representations in Python, Go and Rust lessons."""
from functools import partial


def emit(add):
    _python(partial(add, "Python"))
    _go(partial(add, "Go"))
    _rust(partial(add, "Rust"))


def _python(add):
    counter = ("class Counter:\n    def __init__(self):\n        self.count = 0\n"
               "    def set_count(self, n):\n        self.count = max(0, n)")
    add(1061, "public-bounded-field", "A setter clamps a public instance attribute initialized in __init__.", """
        rule:
          kind: class_definition
          pattern:
            context: |
              class $TYPE:
                  def __init__(self):
                      self.$FIELD = 0
                  def $SET(self, $N):
                      self.$FIELD = max(0, $N)
            selector: class_definition
            strictness: cst
        constraints:
          FIELD: {kind: identifier, regex: '^[a-zA-Z][a-zA-Z0-9_]*$'}
          N: {kind: identifier}
        """,
        counter, counter.replace("self.count", "self._count"), counter,
        "课堂约定内部计数只经设值方法更新。按内置 max 和 ASCII 属性名检查，前导下划线只表示非公开约定，不限制赋值。")

    parent = "class Shape:\n    def preview(self):\n        return Circle()"
    factory = parent + "\n\nclass Circle(Shape): pass"
    add(1062, "construct-direct-subclass", "A parent method constructs the next class, a direct subclass.", """
        rule:
          kind: class_definition
          pattern: |
            class $BASE:
                def $MAKE(self):
                    return $CHILD()
          precedes:
            pattern: 'class $CHILD($BASE): $$$'
          inside: {kind: module}
        """,
        factory, factory.replace("return Circle()", "return Shape()"), parent,
        "只看模块中相邻的两个简单类。核对父类方法无参构造的名称和下一类的直接基类名，假设类名唯一且调用前未被重绑定。")

    # Match the name on each edge, including the declaration of the root.
    chain = ["rule:", "  kind: class_definition", "  pattern: 'class $_($P1): $$$'"]
    for depth in range(1, 9):
        prefix = "  " * depth
        base = f"($P{depth + 1})" if depth < 8 else ""
        chain.extend((prefix + "follows:", prefix + f"  pattern: 'class $P{depth}{base}: $$$'"))
    levels = ["class Level0: pass"] + [f"class Level{i}(Level{i - 1}): pass" for i in range(1, 9)]
    hierarchy = "\n".join(levels)
    add(1074, "eight-ancestors", "Eight adjacent single-inheritance steps lead to a class with no explicit base.",
        "\n".join(chain),
        hierarchy, hierarchy.replace("Level8(Level7)", "Level8(Level6)"), levels[-1],
        "课堂上限为七个显式祖先。只按相邻类声明中的简单基类名逐层核对，忽略隐式 object、多重继承和跨文件引用。")

    comments = "def score():\n    n = 0\n    # n = 1\n    # n = 2\n    # n = 3\n    return n"
    add(1085, "commented-assignments", "At least three function-body comments resemble integer assignments.", r"""
        rule:
          kind: function_definition
          has:
            field: body
            kind: block
            has:
              kind: comment
              nthChild:
                position: 3
                ofRule:
                  kind: comment
                  regex: '^#[ \t]*[A-Za-z_][A-Za-z_0-9]*[ \t]*=[ \t]*(?:0|[1-9][0-9]*)[ \t]*\r?$'
        """,
        comments, comments.replace("    # n = 3\n", ""), comments,
        "课堂上限是两行疑似赋值。仅计函数主体块直接包含的整条注释，等号右侧须为十进制非负整数。说明示例也可能匹配。")

    base_class = "class Shape: pass"
    shapes = base_class + "".join(f"\nclass Tile{i}(Shape): pass" for i in range(1, 12))
    add(1086, "eleven-subclasses", "At least eleven top-level classes name the same direct base.", """
        rule:
          kind: class_definition
          all:
            - has: {field: name, pattern: $BASE}
            - inside:
                kind: module
                has:
                  kind: class_definition
                  nthChild:
                    position: 11
                    ofRule:
                      kind: class_definition
                      pattern: 'class $_($BASE): $$$'
        """,
        shapes, shapes.replace("Tile11(Shape)", "Tile11(Tile1)"), base_class,
        "课堂上限为十个直接子类。假设模块内类名唯一且未重绑定，只统计以该简单名称为唯一显式基类的顶层声明，不含间接子类。")

    method = "def read(self, dot: Dot):\n        return dot.x"
    view = ("class Dot:\n    def __init__(self):\n        self.x = 0\n"
            "    def position(self):\n        return self.x\n\nclass View:\n    " + method)
    add(1090, "adjacent-field-read", "A method returns an attribute initialized in the preceding class.", """
        rule:
          kind: function_definition
          pattern: |
            def $READ(self, $OBJ: $TYPE):
                return $OBJ.$FIELD
          inside:
            kind: block
            inside:
              kind: class_definition
              inside: {kind: module}
              follows:
                pattern: |
                  class $TYPE:
                      def __init__(self):
                          self.$FIELD = 0
                      $$$
        """,
        view, view.replace("return dot.x", "return dot.position()"), method,
        "按简单形参注解核对前一个类的名称和构造时赋值的同名属性。注解不保证实参类型，是否允许直接读取由接口约定决定。")

    parameter = "samples: list[list[list[list[int]]]]"
    samples = f"def size({parameter}):\n    return len(samples)"
    add(1093, "nested-lists", "A parameter annotation starts with four nested list types.", """
        rule:
          kind: typed_parameter
          pattern:
            context: 'def read($ARG: list[list[list[list[$ITEM]]]]): pass'
            selector: typed_parameter
        """,
        samples, samples.replace("list[int]", "int"), parameter,
        "课堂上限为三层。只看普通形参从外向内连续四层 list 注解，假设 list 指内置类型。嵌套可能反映必要的数据维度。")


def _go(add):
    method = "func (c *Counter) SetCount(n int) { c.Count = max(0, n) }"
    counter = "package lesson\ntype Counter struct { Count int }\n" + method
    add(1061, "public-bounded-field", "An exported setter clamps an exported int field of its receiver.", """
        rule:
          kind: method_declaration
          pattern:
            context: 'func ($OBJ *$TYPE) $SET($N int) { $OBJ.$FIELD = max(0, $N) }'
            selector: method_declaration
            strictness: cst
          follows:
            pattern: |
              type $TYPE struct { $FIELD int }
        constraints:
          TYPE: {regex: '^[A-Z]'}
          SET: {regex: '^[A-Z]'}
          FIELD: {regex: '^[A-Z]'}
        """,
        counter, counter.replace("Count int", "count int").replace("c.Count", "c.count"), method,
        "按 Go 1.21 及以上的内置 max 理解。要求结构体、字段和指针接收者方法均以 ASCII 大写字母开头，课堂约定包外只经方法更新计数。")

    read = "func (v View) Read(dot Dot) int { return dot.X + v.Offset }"
    view = ("package lesson\ntype Dot struct { X int }\ntype View struct { Offset int }\n" + read +
            "\nfunc (dot Dot) Position() int { return dot.X }")
    add(1090, "adjacent-field-read", "A receiver method reads a field of another named struct through a parameter.", """
        rule:
          kind: method_declaration
          pattern: 'func ($V $VIEW) $READ($OBJ $TYPE) int { return $OBJ.$FIELD + $V.$OFFSET }'
          follows:
            pattern: |
              type $VIEW struct { $OFFSET int }
            follows:
              pattern: |
                type $TYPE struct { $FIELD int }
        """,
        view, view.replace("dot.X +", "dot.Position() +"), read,
        "用具名结构体及其方法表示课堂对象。仅按相邻声明核对值接收者、另一结构体形参及两者字段名，不推断嵌入字段或接口设计。")

    slices = "package lesson\ntype Grid [][][][]int"
    add(1093, "nested-slices", "A named type starts with four nested slices.", """
        rule:
          kind: slice_type
          inside: {field: type, kind: type_spec}
          has:
            field: element
            kind: slice_type
            has:
              field: element
              kind: slice_type
              has: {field: element, kind: slice_type}
        """,
        slices, slices.replace("[]", "", 1), "[][][][]int",
        "课堂上限为三层。只从具名类型的最外层沿元素类型连续计数切片，不展开别名。多维数据可能确需这样的表示。")


def _rust(add):
    # CST matching distinguishes plain pub from restricted visibility such as pub(crate).
    setter = "impl Counter { pub fn set_count(&mut self, n: i32) { self.count = n.max(0); } }"
    counter = "pub struct Counter { pub count: i32 }\n" + setter
    add(1061, "public-bounded-field", "A public setter clamps a public i32 field of the preceding struct.", """
        rule:
          kind: impl_item
          pattern:
            context: 'impl $TYPE { pub fn $SET(&mut self, $N: i32) { self.$FIELD = $N.max(0); } }'
            selector: impl_item
            strictness: cst
          follows:
            pattern:
              context: 'pub struct $TYPE { pub $FIELD: i32 }'
              selector: struct_item
              strictness: cst
        """,
        counter, counter.replace("pub count:", "pub(crate) count:"), setter,
        "课堂约定 crate 外只经方法更新计数。仅核对相邻声明，结构体、i32 字段和固有方法均须为无限定 pub。实际可见范围还取决于所在模块。")

    read = "fn read(&self, dot: &Dot) -> i32 { dot.x + self.offset }"
    view = ("struct Dot { x: i32 }\nstruct View { offset: i32 }\nimpl View { " + read +
            " }\nimpl Dot { fn position(&self) -> i32 { self.x } }")
    add(1090, "adjacent-field-read", "An inherent method reads a field of another struct through a reference.", """
        rule:
          kind: function_item
          pattern: 'fn $READ(&self, $OBJ: &$TYPE) -> i32 { $OBJ.$FIELD + self.$OFFSET }'
          inside:
            kind: declaration_list
            inside:
              pattern: 'impl $VIEW { $$$ }'
              follows:
                pattern: 'struct $VIEW { $OFFSET: i32 }'
                follows:
                  pattern: 'struct $TYPE { $FIELD: i32 }'
        """,
        view, view.replace("dot.x +", "dot.position() +"), read,
        "用结构体和固有方法表示课堂对象。只按相邻声明核对接收者、另一结构体的共享引用及两个字段名。同模块内直接读取也可能符合设计。")
