# 整数位移的计数与位宽

[位移分析](../../jstring/shifts.py)查询完整的二元表达式 `左操作数 << 计数`、`左操作数 >> 计数` 或 `左操作数 >>> 计数`。它单独描述位移前的整数计数与语言如何处理该计数。只读取源码及已有事实，不按输入计数构造大整数，不计算位移结果，也不写回后续表达式。

例如 Java 的 `byte x` 与 `int n` 在 `if (n < 30 || n > 33) return 0;` 之后执行 `x << n`。左操作数提升到 32 位，计数区间为 [30, 33]。`negative` 是 `none`，`atLeastWidth` 与 `outside` 均为 `some`。实际距离集合是 [0, 1] 与 [30, 31]。同样的计数用于 Go 的 `uint32` 时全部按原值使用。

## 怎样读结果

- `operator` 记录运算符。`operand.type` 和 `operand.bits` 给出左操作数在此次运算中的类型和位宽。Python 内建整数没有固定宽度，使用 `null`。位宽未获证明时保留未知。
- `count` 是右操作数的整数集合。`values` 表示有限集，`intervals` 表示升序、互不重叠的闭区间。绝对值超过 2⁵³−1 的整数使用十进制字符串。
- `negative` 检查计数小于零，`atLeastWidth` 检查计数达到或超过固定宽度，`outside` 检查两条件的并集。对没有固定宽度的 Python 整数，第二个条件恒不成立。
- `all`、`some`、`none` 分别表示给定集合中全部、部分、无一满足条件。例如宽度 32、计数集合 {−1, 40} 时，两个单项均为 `some`，并集为 `all`。集合保守包含可能值，不能由 `some` 推断每类在运行时都会出现。即使 `complete=true` 也不能证明可达。
- `behavior.negative` 与 `behavior.atLeastWidth` 描述语言规则，独立于此次计数是否满足相应条件。只有每个输入都能确定使用的计数时才给出 `effectiveCount`。不作运行时资源、编译结果或诊断承诺。
- `evidence` 只记录文件、行、字节区间及对应角色。未获证明的查询给出 `complete=false`、`reasons`，三个分类均为 `unknown`。部分证据可以保留。

## 规范依据与边界

| 语言 | 运算语义 | 此处采用的子集 |
| --- | --- | --- |
| Java | [JLS §5.6](https://docs.oracle.com/javase/specs/jls/se25/html/jls-5.html#jls-5.6) 和 [§15.19](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html#jls-15.19) 规定两侧分别提升。左侧为 `long` 时保留计数低六位，其余受支持的整数提升为 `int`，保留低五位。两种越界行为均为 `mask`。 | 原始整数类型、可验证的字面量、稳定初值及受支持的显式转换。右侧是 `long` 或返回目标是 `long` 均不改变左侧提升规则。排除装箱类型。 |
| JavaScript、TypeScript、TSX | [ECMAScript Number 的三种位移](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-numeric-types-number-leftShift) 将右侧转为无符号 32 位后模 32，行为为 `mask`。[BigInt 另有规则](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-numeric-types-bigint-leftShift)。 | 只接受两侧均能证明为精确整数的 Number 常量表达式或稳定局部初值。排除 BigInt、混合类型、舍入和动态强制转换。[TypeScript 类型标注会被擦除](https://www.typescriptlang.org/docs/handbook/2/basic-types.html#erased-types)，参数标注本身不足以证明运行时值。TSX 只验证普通函数中的表达式，未验证 [JSX 转换](https://www.typescriptlang.org/docs/handbook/jsx.html)。 |
| ArkTS | [华为 ArkTS 位运算符指南](https://developer.huawei.com/consumer/en/doc/harmonyos-guides/arkts-language-guide-advanced-operators/) 中 `number` 的位移按 32 位和模 32 处理。 | 仅验证普通函数中的整数常量及其局部拷贝。其他方言、数值类型和框架语法未验证。 |
| Python | [内建整数的位运算](https://docs.python.org/3/library/stdtypes.html#bitwise-operations-on-integer-types) 没有固定字长限制，负计数引发 `ValueError`，上界行为记为 `unbounded`。 | 只接受可证的内建整数常量表达式和稳定局部初值。不根据标注推定内建运算，不处理运算符重载。 |
| Go | [位移运算](https://go.dev/ref/spec#Arithmetic_operators) 不设计数上限，非负计数达到位宽仍为 `defined`，运行时负计数引发 `panic`。[无类型计数常量必须能表示为 uint](https://go.dev/ref/spec#Operators)。 | 左侧限可证的 8、16、32、64 位非常量整数，含 `byte`、`rune`。显式排除负计数常量、未决常量结果、未知平台宽度和被遮蔽的预声明类型。右侧的 `int` 仅在有界且无需猜测平台范围时采用。 |
| Rust | [Rust Reference 的溢出条件](https://doc.rust-lang.org/reference/expressions/operator-expr.html#overflow) 包含负计数和达到左侧位宽的计数，均标为 `overflow`。 | 限可证的有符号、无符号 8、16、32、64、128 位整数。平台宽度、未决左侧类型、重载和类型遮蔽保留未知。不推定编译选项和运行时是否 panic。 |
| C、C++ | [C11 草案 §6.5.7](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=112) 与 [C++ 草案 expr.shift](https://eel.is/c++draft/expr.shift) 以提升后左侧类型的位宽为准。内建位移的负计数或过大计数会导致未定义行为。 | 这里没有 ABI 或 C++ 重载解析证据，保留未知。 |

[整数转换分析](numeric_conversions.md)提供固定宽度类型、整数集合和截断运算。掩码距离沿用无符号五位或六位的集合映射。Java `int`、Rust `i32` 和 Go `int` 查询相应位置的既有数据流证据，支持部分条件约束。其他固定宽度参数可能只获得整个声明值域。Web 语言和 Python 使用已有标量常量求值。复合赋值、未知调用的结果和超出支持范围的运算保留未知。固定宽度整数读取沿用每次 128 个节点、16 层递归、8 个备选或区间和 64 个证据位置的限制。动态语言的局部初值追溯上限为 16 层，另受原标量求值预算限制。

这些教学事实与 [CWE-1335](https://cwe.mitre.org/data/definitions/1335.html) 讨论的计数条件有关。达到位宽可能是语言规定的正常运算，掩码也可能符合作者意图。这里没有验证结果是否意外、调用是否可达、程序是否可编译或业务后果。不能将分类数量解释为实际错误或漏洞数量。

## 冻结的教学样例

[生成与评分脚本](shift_counts.py)先于实现固定源码、选择位置、预期分类、全部计数集合和未知对照。对固定宽度逐一组合各类型和运算符，计数覆盖 −1、0、宽度前后、两倍宽度，另有跨零、跨上界和跨整个周期的小区间。Rust 通过参数条件测试溢出，常量只取界内值。Go 通过运行时局部值测试负数。Java 另测 `long` 计数及分支二选一。其余语言使用整数常量和局部拷贝。预期值逐点枚举小区间，用按位与计算掩码距离，独立于分析器的区间映射。

基线将旧的 `state`、`value`、`constraints` 用于右操作数，衡量能否给出相同计数集合。新查询选中整个表达式，同时核对运算符、左侧类型和位宽、计数集合、三项分类、行为以及实际距离集合。每次重复查询须一致，定位失败、解析错误、重复输入和摘要变化均阻止评分。未知对照只检验完整位移事实是否保持未知，旧查询在部分对照中能读出右侧常量。旧版没有完整位移分类。

| 语言 | 已标注 | 旧计数正确 / 未知 | 新事实吻合 | outside 全部 / 部分 / 无一 | 未知对照保持未知 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Java | 330 | 225 / 105 | 330 | 180 / 60 / 90 | 3 / 3 |
| Go | 340 | 340 / 0 | 340 | 180 / 60 / 100 | 3 / 3 |
| Rust | 200 | 200 / 0 | 200 | 40 / 60 / 100 | 3 / 3 |
| Python | 36 | 36 / 0 | 36 | 8 / 0 / 28 | 3 / 3 |
| JavaScript | 54 | 54 / 0 | 54 | 36 / 0 / 18 | 4 / 4 |
| TypeScript | 54 | 54 / 0 | 54 | 36 / 0 / 18 | 4 / 4 |
| TSX | 54 | 54 / 0 | 54 | 36 / 0 / 18 | 4 / 4 |
| ArkTS | 54 | 54 / 0 | 54 | 36 / 0 / 18 | 3 / 3 |
| C | — | — | — | — | 1 / 1 |
| C++ | — | — | — | — | 1 / 1 |

在这些样例中，旧查询已回答的计数均正确，新查询没有已标注未知、分类错误或其他字段误判。相同模板的不同语言版本分别报告，不能外推为独立语料准确率。[专项单测](../../tests/test_shifts.py)另核验 56 组区间的距离集合、类型遮蔽、赋值后的条件、精度、预算和快照隔离。

### 复现与耗时

在隔离目录中使用相同 Python 依赖，先放入 0.12.0 的 `jstring` 与同一份评分脚本。锁定样例和旧查询后，换成带整数转换模块的待验代码，重放旧查询并直接调用 `shifts.describe`。每份报告保留逐项回答。命令只解析源文本，不编译或运行教学函数。

```sh
python -B -m evaluation.quality.shift_counts --mode freeze --cases oracle.json
python -B -m evaluation.quality.shift_counts --mode baseline --cases oracle.json --out baseline.json
# 切换到待验版本
python -B -m evaluation.quality.shift_counts --mode baseline --cases oracle.json --out replay.json
python -B -m evaluation.quality.shift_counts --mode shifts --cases oracle.json --out shifts.json
python -B -m unittest discover -s tests -p test_shifts.py
```

在同一台 Linux 机器、Python 3.13.5 上，单次完整查询清单的首次查询与同快照复查累计分别为 890 / 153 毫秒（0.12.0 旧查询）、783 / 137 毫秒（待验版本旧查询）、452 / 65 毫秒（位移查询）。首次查询包含创建快照和定位表达式。旧查询请求三类公开事实，位移查询直接测量分析函数，复查复用同一个节点和数据流实例。两条路径工作量不同，不能据此推断整体性能变化。

- 查询摘要为 `51527cb6a4988bb5a6eb62533cabbf2362c9745ada487990fd963b933aea60fe`。
- 含标签样例摘要为 `39c5bea66d542f22c851f6b42f1bc82e2ab29909cd71013248d3fc6b69896dc5`。
- 旧预测及其重放摘要均为 `db36d4f2cc2b39921dc17a829ed12c0d710a34e7075c8f19a9f6de03c743535d`。
- 位移预测摘要为 `bd39d943b52bfc9f773a24aec7b6b3f0b3b41d89e1ecf6a6da23672ee782d7df`。
