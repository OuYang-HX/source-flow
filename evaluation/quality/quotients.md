# 整数除法的取整、余数与边界

[商余分析](../../jstring/quotients.py)针对选中的完整二元表达式，给出两侧整数集合、整数商和余数集合。选择 `%` 时也提供对应整数商的事实。所有事实只在本次查询中使用，不改写已有标量或分支状态。

| 表达式 | 取整 | 整数商 | 余数 | 商有非零小数部分 |
| --- | --- | ---: | ---: | --- |
| Java、Go、Rust 的 `-7 / 3` | 向零 | −2 | −1 | 是 |
| Python 的 `-7 // 3` | 向下 | −3 | 2 | 是 |
| Python 的 `7 % -3` | 向下 | −3 | −2 | 是 |
| Java、Go、Rust 的 `-6 / 3` | 向零 | −2 | 0 | 否 |

## 字段和假设

- `operator` 和 `type` 表示所选运算及其算术类型。`rounding` 为 `towardZero` 或 `floor`。`remainderSign` 表示非零余数的符号跟随被除数 `dividend` 或除数 `divisor`。
- `fractional` 检查精确数学商是否含非零小数部分，等价于余数非零。即便遇到整数商溢出，这个问题也与结果能否由目标类型表示分开处理。例如有符号最小值除以 −1 在数学上可整除。
- `zeroDivisor` 检查除数为零。`quotientOverflow` 检查有符号最小值除以 −1 的组合。选择 `%` 时这个分类仍然针对对应的商。`behavior` 给出两种边界的运行时规定，`notApplicable` 表示该类型没有这种有符号商溢出。
- 三个分类的 `all`、`some`、`none` 表示给定输入组合全部、部分或无一满足条件。`unknown` 表示未获得判定。出现可能除零、Rust 的有符号商溢出或预算不足时，`complete=false`，`reasons` 解释原因。已证明的边界状态可以保留，`fractional` 为 `unknown`，不报告商和余数。
- 原始数值统一放在 `numbers` 下。`dividend`、`divisor` 是输入，`quotient`、`remainder` 是输出。每项都用 `intervals` 表示互不相邻的升序闭区间，单个数的上下界相同。绝对值超过 2⁵³−1 的整数写成十进制字符串。隐藏原始数字时移除整个 `numbers` 字段。`evidence` 仅给出文件、行、字节区间和角色。
- 输入是两个保守集合的笛卡尔积。例如同一条件控制两个变量时，两者的取值可能相关，乘积会包含无法同时取到的组合。商和余数也分别投影，不能任意配对。`some` 不保证运行时两类都出现，`complete` 不证明可达性或程序可编译。取整可以符合设计意图，无法仅凭余数非零认定计算错误。

## 适用的语言子集

| 语言 | 依据与适用范围 |
| --- | --- |
| Java | 依据 [JLS §5.6 的数值提升](https://docs.oracle.com/javase/specs/jls/se25/html/jls-5.html#jls-5.6)、[§15.17.2 的整数除法](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html#jls-15.17.2) 和 [§15.17.3 的余数](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html#jls-15.17.3)。两侧原始整数提升为 `int` 或 `long`。向零取整，非零余数符号跟随被除数。除零引发 `ArithmeticException`。最小值除以 −1 的商回绕为最小值，余数为零。 |
| Go | [整数运算](https://go.dev/ref/spec#Arithmetic_operators) 向零取整，非零余数符号跟随被除数。支持带明确位宽的 8、16、32、64 位整数以及一部分[无类型整数常量](https://go.dev/ref/spec#Constant_expressions)。运行时除零会 panic，有符号最小值除以 −1 时商回绕，余数为零。常量零除数和不可表示的常量结果保留未知。没有猜测平台 `int` 位宽。 |
| Rust | [算术运算符](https://doc.rust-lang.org/reference/expressions/operator-expr.html#arithmetic-and-logical-binary-operators) 向零取整，非零余数符号跟随被除数。限类型明确的 8、16、32、64、128 位整数。除零和[有符号最小值配 −1](https://doc.rust-lang.org/reference/expressions/operator-expr.html#overflow) 对 `/` 和 `%` 都会触发运行时检查。保留平台相关类型、未决推断和重载的未知状态。 |
| Python | [内建整数的地板除法与取模](https://docs.python.org/3/reference/expressions.html#binary-arithmetic-operations) 采用向下取整，非零余数符号跟随除数。除零引发 `ZeroDivisionError`。只查询 `//` 和 `%`，限已有标量求值能够确认的内建整数常量和稳定局部初值。参数标注不足以确认内建整数。排除 `/`、浮点、字符串格式化和运算符重载。 |

Java、Go 和 Rust 沿用[整数转换分析](numeric_conversions.md)的类型、常量、局部绑定和转换证据。Java 的 `int` 以及 Rust 未改写的 `i32` 参数可采用相应位置的数据流约束。其他参数可能只获得声明值域。等类型的 Java 整数条件表达式可合并两个分支。分析只验证所选表达式的算术，未检查编译期诊断、目标赋值或后续用途。

对每个非零除数 d，先把运算转成除以正整数 |d| 的向下取整。向零取整时沿被除数正负分段，负数按绝对值运算并恢复符号。向下取整且除数为负时对两侧取反，再将余数取反。每段内相邻整数的商最多差一，端点即可确定商区间。区间长度达到 |d| 时，正模余数覆盖 [0, |d|−1]，较短区间至多跨一次周期边界。最后合并区间，按需要处理有符号回绕。实现不枚举被除数的大值域。

每次最多枚举 8 个除数，最多组合 32 对被除数区间和除数，每个集合最多保留 8 个区间。固定宽度读取沿用 128 个表达式节点、16 层递归和 64 个证据位置的限制。Python 局部初值追溯限制为 16 层，另受标量求值预算限制。

## 冻结的教学样例

[生成与评分脚本](quotients.py)在实现前固定源码、字节选择、分组、输入组合、预期结果和未知对照。对每种类型分别取被除数 −7、−6、−1、0、1、6、7 和除数 −3、−2、2、3，去掉不适用于无符号类型的负数。两种运算符都查询。另测零除数、最小值除以 −1、Java 和 Rust 的有界参数区间及 Java 的两组独立条件选择。Rust 的异常边界使用受条件约束的 `i32` 参数。期望值通过精确有理数逐对取整，余数由被除数减去数学商与除数的积得到。标签在查询结束后关联。

旧查询按 `state`、`value`、`constraints` 提取所选表达式的整数结果，选中 `%` 时只比较余数。完整新事实同时核对输入、商、余数、类型、取整、符号和三种分类。表中正常组包含定义了回绕结果的 Java、Go 边界。异常组包含可能除零或 Rust 商溢出，检查已证明的边界状态和应当缺失的输出。未知对照单列。查询重复、选择不准、解析失败、样例摘要变化或同快照答案不一致均阻止评分。

| 语言 | 正常查询 | 旧结果正确 / 未知 | 新事实吻合 | fractional 全部 / 部分 / 无一 | 异常组吻合 | 对照保持未知 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Java | 152 | 45 / 107 | 152 | 68 / 30 / 54 | 18 / 18 | 3 / 3 |
| Go | 296 | 0 / 296 | 296 | 160 / 0 / 136 | 16 / 16 | 3 / 3 |
| Rust | 384 | 40 / 344 | 384 | 202 / 22 / 160 | 12 / 12 | 3 / 3 |
| Python | 56 | 56 / 0 | 56 | 32 / 0 / 24 | 2 / 2 | 3 / 3 |

此批旧查询已答的结果均正确，异常组均未给出整数结果。新查询的正常组没有未知或误判，异常组均保留边界状态和不完整原因。[专项单测](../../tests/test_quotients.py)另以有理数逐点核验 1,900 组区间，测试整型提升、大整数精度、结果脱敏、预算及快照隔离。这些样例用于开发，未测量其他程序的准确率。

在同一隔离目录中使用同一份脚本，先锁定样例和 0.12.0 基线，再放入带整数转换和商余分析的待验版本。只解析教学源码，不导入、编译或执行目标函数。

```sh
python -B -m evaluation.quality.quotients --mode freeze --cases oracle.json
python -B -m evaluation.quality.quotients --mode baseline --cases oracle.json --out baseline.json
# 切换到待验版本
python -B -m evaluation.quality.quotients --mode baseline --cases oracle.json --out replay.json
python -B -m evaluation.quality.quotients --mode quotients --cases oracle.json --out quotients.json
python -B -m unittest discover -s tests -p test_quotients.py
```

在同一台 Linux 机器、Python 3.13.5 上，单次清单首次查询与同快照复查累计分别为 890 / 203 毫秒（0.12.0 旧查询）、1,007 / 226 毫秒（待验版本旧查询）、372 / 100 毫秒（商余分析）。首次查询含创建快照和定位表达式。旧查询走三类公开事实，商余分析直接调用 `quotients.describe`，复查复用节点和数据流实例。工作量和入口不同，不据此推断整体速度变化。

- 查询摘要为 `410ac035fab55183ec076858066a2bb187e51893e587c5e8ba59a277f0d50745`。
- 含标签样例摘要为 `098ccbbb317a238c435e1e5ccc05e7a2d5a55b39836427f92debd98b2e4ec8f3`。
- 旧预测及其重放摘要均为 `6fe7f0cf6d7e9a6f7b2f616ec82a7d87105fff2a15590aa3960e241e5585f1b6`。
- 商余预测摘要为 `08b443dd543396ca7d4cc65bde8afd713f1a3de53ae3d55750d30406e9af8613`。
