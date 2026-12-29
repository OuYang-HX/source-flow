# 显式整数转换的取值集合

用 `Inspector.at(..., facts="conversions")` 选中完整的转换表达式。[实现](../../jstring/conversions.py)只读源码。它给出转换前后的数学整数集合、目标类型及证据，独立于原有的 `value`、`state` 和 `constraints`。不会把计算结果写回后续表达式。

例如 Java 中 `if (x < 126 || x > 130) return 0;` 之后的 `(byte) x`，若 `x` 是 `int` 参数，输入闭区间为 [126, 130]。输出包含两个闭区间 [−128, −126] 和 [126, 127]。只有 126、127 保值，因此 `preservation` 为 `some`。

## 如何读取

- `target` 记录 `name`、`bits`、`signed`、`lower`、`upper`。能证明操作数具体类型时同时给出 `source`。无类型常量或未确定具体宽度的局部值可能缺少这一字段。
- `input`、`output` 用 `values` 表示有限集，或用 `intervals` 表示互不重叠的升序闭区间。绝对值大于 2⁵³−1 的整数使用十进制字符串，以免 JSON 消费端舍入。
- `all`、`none`、`some` 分别表示给定输入集合中全部、无一、部分元素保值。按每个输入比较数学值。即便 0 和 256 都转成 0，两个输入的保值结论也不同。
- 输入集合保守包含可能值。赋值分支之间的相关性、区间乘法空洞等会引入额外值。因此 `some` 不能证明运行时两类值均会出现，`complete` 也不能证明此处可达。
- `evidence` 只含文件、行号、字节位置和角色。嵌套转换逐层求值，外层输入取内层输出。求值失败时 `complete=false`、`preservation=unknown`，`reasons` 给出原因。

## 来源与适用范围

| 语言 | 求值依据 | 限制 |
| --- | --- | --- |
| Java | [JLS §4.2.1](https://docs.oracle.com/javase/specs/jls/se25/html/jls-4.html#jls-4.2.1) 和 [§5.1.2–4](https://docs.oracle.com/javase/specs/jls/se25/html/jls-5.html#jls-5.1.2) 的 `byte`、`short`、`char`、`int`、`long` | `char` 按无符号 16 位处理。对 `int` 绑定和已确认的 `int` 条件表达式可查询原数据流。其他类型依赖不变参数或唯一稳定初始化式。 |
| Rust | [Rust Reference 的整数转换](https://doc.rust-lang.org/reference/expressions/operator-expr.html#numeric-cast)，有符号和无符号 8、16、32、64、128 位 | 限简单独立函数中的 `as`。存在不明导入、类型遮蔽、平台位宽、算术宽度待推断等情况时保留未知。 |
| Go | [Go 规范的常量转换与非常量整数转换](https://go.dev/ref/spec#Conversions)，有符号和无符号 8、16、32、64 位，另支持 `byte`、`rune` | 常量必须能由目标类型表示。非常量才按目标宽度截取。只识别能排除同名函数、局部绑定和包声明的直接转换。隐式导入名不明时保留未知。 |

对可转换的整数，令目标下界为 L、位数为 w，结果为 L + ((x − L) mod 2ʷ)。区间覆盖完整周期时取整个目标值域，否则最多跨一次边界。保值判断只需比较输入和目标值域。可与 [LLVM ConstantRange 的截断与扩展操作](https://llvm.org/doxygen/classllvm_1_1ConstantRange.html) 对照。本实现没有生成 LLVM IR 或运行编译器。检查范围限显式转换，和 [Clang UBSan 的隐式转换检查](https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html) 不同。

支持有界的整数加、减、乘和一元正负号。超出支持范围的算术、浮点舍入、未经确认的 C/C++ 平台宽度、指针和无法证明的操作数保留未知。每次选择最多读取 128 个表达式节点、递归深度 16，最多 8 个备选或区间、64 个证据位置。各语言原有的语法和数据流预算仍生效。

这些事实能描述 [CWE-197](https://cwe.mitre.org/data/definitions/197.html) 讨论的窄化丢值，以及 [CWE-195](https://cwe.mitre.org/data/definitions/195.html) 和 [CWE-196](https://cwe.mitre.org/data/definitions/196.html) 的符号转换数值条件，属于 [CWE-681](https://cwe.mitre.org/data/definitions/681.html) 涉及的部分运算。无法据此判断转换意图、错误用途、后果或安全覆盖率。

## 冻结的教学样例

[生成与计分脚本](numeric_conversions.py) 在求解器实现前固定每种语言所有源类型与目标类型组合。每对类型检查整个参数值域，再取源上下界、−1、0、1、目标上下界与相邻整数，去重并限制在源值域内。逐一构造字面量、局部拷贝和合法的邻值加减表达式。Go 跳过不可表示的直接常量。Java 额外覆盖二选一赋值和正反两种条件约束。小集合的预期结果由独立的字节切片和有符号解码计算，完整参数值域由宽度和符号的集合关系推导。不同语言的样例保持独立。

| 语言 | 源 × 目标 | 已标注查询 | 旧事实给出正确结果集合 | 旧事实未知 | 新事实完整吻合 | 全部 / 部分 / 无一保值 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Java | 5 × 5 | 846 | 78 | 768 | 846 | 604 / 84 / 158 |
| Rust | 10 × 10 | 1,840 | 0 | 1,840 | 1,840 | 1,300 / 60 / 480 |
| Go | 8 × 8 | 1,074 | 0 | 1,074 | 1,074 | 836 / 38 / 200 |

旧事实按所选表达式的 `state`、`value`、`constraints` 提取结果集合。新事实同时核对输入、输出、目标类型及保值分类，检查证据非空。两次查询必须命中同一字节范围且结果一致。三种语言的旧事实均无已答错误，新事实均无未知或错误。另列的未知对照均保留未知，Java、Rust、Go 各 3 个，C、C++ 各 1 个。两种版本重放旧查询的预测一致。这是预先确定的开发样例，不能外推到其他程序或未验证平台。

复现时在使用相同 Python 依赖的隔离目录内，先放入旧版 `jstring` 和同一份脚本，再替换为待验版本。保留同一个冻结文件。首次查询和同快照复查的耗时分别在每份报告的 `coldNs`、`warmNs` 中，两个模式请求的事实不同。

```sh
python -B -m evaluation.quality.numeric_conversions --mode freeze --cases oracle.json
python -B -m evaluation.quality.numeric_conversions --mode baseline --cases oracle.json --out baseline.json
# 切换到待验版本
python -B -m evaluation.quality.numeric_conversions --mode baseline --cases oracle.json --out baseline-replayed.json
python -B -m evaluation.quality.numeric_conversions --mode conversions --cases oracle.json --out conversions.json
python -B -m unittest discover -s tests -p test_conversions.py
```

- 查询摘要为 `f1e239bba7706bf2f67e3470ef670580e128265e7ca680fc2e7adb1dfbb304aa`。
- 含标签样例摘要为 `e80816e5f2a6322f7679c7cfa41ffffa5eb07399b2af4a406b2d3c260114872b`。
- 旧预测摘要为 `717bf20a772f40c3cf120fea2848d789bec14ca37041fcb9f582ec4bbf19796d`。
- 新预测摘要为 `032586f929b5535ab623d55a1ff86cf51c1e158521cd858b61429772616d72e7`。

[专项单测](../../tests/test_conversions.py) 另含 50 组跨边界区间的小范围枚举，以及原始标识符别名、分组声明遮蔽、推断宽度、预算和快照隔离等回归用例。
