# 源码复杂度

选中一个完整语法节点，指定 `metric` 和含端点的整数上限 `maximum`（0 到 65535，排除布尔值）。仅当指标严格大于上限时返回 `over-limit`，相等或较小时返回 `within-limit`。结果只含计数、判定和前提，不回传词元或源码。

可以直接用 `Inspector.decide` 传入 ast-grep 记录中所选节点的 UTF-8 字节范围。例如下面的表达式体积恰好等于上限。

```python
from jstring import Inspector, Request

source = b"def sketch(radius): return radius + radius"
start = source.index(b"radius + radius")
view = Inspector({"drawing.py": source})
decision = view.decide(Request("drawing.py", start, len(source), "source_complexity",
                               {"metric": "halstead-volume", "maximum": 3}))
print(decision.to_dict())
```

在 `review` 中使用 `--facts source_complexity --contract '{"metric":"cyclomatic","maximum":4}'`。用 `--capture` 指定函数节点或 SQL 搜索式 CASE。报告会保留指标采用的前提。对异步代码、预处理或其他未支持语法，先检查决定原因和 `complete`，不可把缺少计数当成零。

## 分支计数（cyclomatic）

在 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、C、C++ 和 Rust 中选中完整函数或方法。只统计函数体，起点为 1，每个书写出来的二元选择增加 1。结果中的 `decisions` 是选择次数，`complexity` 为其加一。

- 普通 if、else if、elif、嵌套 if、条件表达式各计一次。单独的 else 不增加计数。
- 带测试条件的循环和可识别的迭代循环各计一次。每个普通短路与、或及空值合并运算各计一次。例如 `if (visible && ready) draw();` 在没有其他分支时得到 3。
- SQL 单独选中一个搜索式 `CASE WHEN … THEN … END`。每个 WHEN 计一次，条件整体视为一次测试，ELSE 不计。简单式 CASE、嵌套 CASE 和子查询保留未决。

按语法统计，包括不可达分支。假定调用是原子操作，运算符采用通常的短路语义，无外部宏替换和隐式异常边。结果不能说明实际可行路径数、覆盖率或运行成本。异常流、未知分派、嵌套函数、显式宏、缺少测试的无限循环等超出支持范围。只接受已识别的语法组合，即使语法合法也可能保留未决。

## Halstead 体积（halstead-volume）

在上述语言及 SQL 中选中完整算术表达式。只接受标量名字、无符号十进制数字串、分组括号和语法支持的二元 `+`、`-`、`*`、`/`、`%`、`//`、`**`。假定名字指代标量，不解析绑定或求值。括号、空白、注释不计。名字与整数按原始拼写区分。

`operators` 与 `operands` 是操作符和操作数的出现次数，两者之和为长度 N（`length`）。`distinctOperators` 与 `distinctOperands` 是各自的不同拼写数，两者之和为词汇量 n（`vocabulary`）。体积为 N × log₂(n)，通过整数比较 nᴺ > 2ᵐ 判定是否超过上限 m。例如 `(width + 7) * width` 的 N 为 5，n 为 4，体积恰为 10。

两种指标都限制在 65536 字节、4096 个语法节点和 64 层深度内（根深度为 0）。C 和 C++ 还对整个翻译单元应用同一限制并检查预处理指令。超过预算时保留未决，不以部分计数作答。
