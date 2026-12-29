# 0.18 实参来源、文本长度与整数加宽

这轮要回答一个普通的代码检视问题。两个参数都是整数，位置交换后类型检查照样通过。仅凭名称和类型，无法知道作者希望哪个来源传给哪个位置。工具可以先独立查出实参的来源，再按使用方给出的参数对应关系做比较。

## 按位置核对

本例只解析字符串中的 Java。标识符和表达式的范围均为 UTF-8 半开字节区间。生产方可以直接使用 ast-grep 传入的准确区间。例中的 `index` 只用于为这段没有重名的固定示例制作输入。

```python
from jstring import Inspector

src = ("class Chart { static int join(int row, int col){return row+col;}"
       " static int draw(int north, int west){int r=north; int c=west; return join(c,r);}}")
raw = src.encode()

def ref(name):
    start = raw.index(name.encode())
    return {"start": start, "end": start + len(name.encode())}

view = Inspector({"Chart.java": src})
point = ref("join(c,r)")
query = ("Chart.java", point["start"], point["end"])
name = "argument_origins"
plain = view.at(*query, facts=name)["facts"][name]
assert plain["complete"] and "verdict" not in plain
roles = {"target": ref("join"), "pairs": [
    {"parameter": ref("row"), "source": ref("north")},
    {"parameter": ref("col"), "source": ref("west")},
]}
fact = view.assess(*query, fact=name, contract=roles)["facts"][name]
assert fact["verdict"] == "permuted"
assert plain == view.at(*query, facts=name)["facts"][name]
```

`inspect --facts argument_origins --contract` 使用相同的 JSON 对象。每个形参必须提供一次，来源是调用方入口形参或可确认的常量位置。相同值的两个字面量保留不同身份。没有约定时输出来源和路径，不推断顺序是否符合意图。部分未知仍可返回其他位置的证据，整个调用的 `verdict` 保持 `unknown`。第一版限定于[单类 Java 静态调用](argument_origins.md)与[单一 C 翻译单元内的标量调用](c_argument_origins.md)，不展开宏、间接调用和动态派发。更大的快照和间接来源会使适用范围收窄。不得以裁掉依赖的方式制造唯一性。

`extensions` 还可使用 `{"required":"sign"}` 或 `{"required":"zero"}`。即使实际扩展方式不同，也要对照最高位和要求的高位。部分值才有差异时返回 `some-different`。长度则使用 `Inspector.measure_text(..., required_unit="unicode-scalars")`，保留原生单位、各单位计数和比较。没有默认的目标单位。

## 同一批问题的对照

[协议清单](controls/portable/portable18-lock.json)固定四个生成器、评分器、输入、标签与列入方式。[原始答案](results/portable/original/)来自 0.17，摘要由[原始清单](controls/portable/baseline18.json)固定。实参旧版保留的是参数个数、类型、绑定或到达信息，不能把它们的肯定答案当作正确来源。新旧答案的比较范围见各分项报告。下表的结果来自[原始逐项复算](results/portable/summary.json)。

| 任务 | 问题数 | 首次可用信息与当前结果 | 进入矩阵 |
|---|---:|---|---:|
| Java 实参 | 61 | 112/129 个位置查到精确来源。48 个调用完整，10 个部分可解，3 个未解析 | 20 |
| C 实参 | 53 | 93/114 个位置查到精确来源。38 个调用完整，10 个部分可解，5 个未解析 | 30 |
| [C、C++ 整数加宽](portable_extensions.md) | 370 | 旧版在 244 处均未确认。新查询确定 244 处，126 个保护项均未决。保留首次实现未处理的 100 个位置及修订说明 | 196 |
| [C、C++ 文本长度](portable_text.md) | 380 | 旧版在 284 处均未确认。新查询确认 284 处，96 个保护项均未决。其中 10 个非法要求只能通过底层接口构造 | 88 |

总计 864 个问题，其中 854 个经公共入口重新核对。[覆盖统计](results/portable/coverage.json)只取 334 个预先指定的来源、表达式与位置组合。有效来源和未知都有保留，不把保护项计为普通阴性。264 次长度对照只有 88 个语言内位置，每处取 Unicode 标量数作为要求。扩展只取一次相反方式的比较，另有 48 个混合输入不纳入二分。调用仅纳入 Java、C 的顺序组以及 C 的变量组。Java 的类比变量组继续展示为迁移测试。

| 窄问题 | 语言 | 不符合要求 | 符合要求 |
|---|---|---:|---:|
| 135 原生长度与标量数不等 | C / C++ | 16 / 31 | 14 / 27 |
| 192 原生补零而要求符号位 | C / C++ | 24 / 25 | 24 / 25 |
| 194 原生符号扩展而要求补零 | C / C++ | 24 / 25 | 24 / 25 |
| 683 来源完整但顺序不符 | Java / C | 13 / 8 | 7 / 4 |
| 688 变量来源超额重复或被替换 | C | 13 | 5 |

所有九格均有两个方向的准确证据。样例是自写教学代码，部分来自共同模板，复测也使用过已见的输入。结果可验证这些具体源码事实，不能用于估计真实 PR 的误报率和漏报率。[新矩阵](results/portable/overview.csv)包含 957 个现行编号，79 个仅有语法例对、42 个有局部事实对照、6 个有 Java 场景评分、830 个仍缺练习。原有规则和六类 Java 的评分集合均未动。

## 只改性能时怎样确认结果不变

`Inspector` 按语法节点与语言在当前快照缓存最多 512 个不可变作用域。对外继续返回新列表。位置证据只在四个字段和内部两个偏移都为普通不可变值时走快速复制，其他结构递归复制。绑定索引用显式栈压入子节点。不可变值增加来源证据时保留全部其他字段，证据上限照旧。更新快照后不共享作用域缓存。[隔离测试](../../tests/test_snapshot_cost.py)覆盖修改返回值、重复位置、淘汰、改名和旧快照释放。

0.17 为 `175a5c7`，仅含新分析的版本为 `9ff8d5d`，优化版为 `043496e`。同机固定逻辑 CPU，每种对照两轮，正反次序交替，合计每版每种对照 48 个样本。每轮 8 对进程，每进程预热后测量 3 次。每个样本核对完整回答摘要。表格为毫秒，中位数及括号内的最邻秩 P95。状态和可达性各查 150 个文件的 300 个位置，模拟 PR 改动 100 个函数中的一个。

| 工作量 | [0.17 对照 A](results/portable/timing-scopecost-lock17-a.json) 与 [B](results/portable/timing-scopecost-lock17-b.json) | 同轮优化版 | [优化前 C](results/portable/timing-scopecost-portablebase-c.json) 与 [D](results/portable/timing-scopecost-portablebase-d.json) | 同轮优化版 |
|---|---:|---:|---:|---:|
| 状态与约束，首次 | 147.641 (161.686) | 139.407 (161.358) | 149.329 (168.536) | 139.801 (159.388) |
| 状态与约束，重复 | 9.867 (12.529) | 7.395 (10.444) | 9.996 (13.209) | 7.343 (10.410) |
| 可达性，首次 | 131.884 (153.371) | 124.827 (141.933) | 135.241 (151.212) | 126.228 (138.389) |
| 可达性，重复 | 5.543 (8.070) | 3.969 (6.128) | 5.602 (7.279) | 3.977 (6.296) |
| 模拟 PR | 22.708 (27.310) | 21.294 (25.480) | 22.857 (27.441) | 21.470 (27.781) |

只比较优化前后，PR 的 P95 高了 0.340 毫秒，约 1.24%。中位数降低约 6.07%。本机负载与样本数量都会影响尾部，不能据此承诺某台机器的延迟。

独立回放的六组 [140 份证据](results/portable/unchanged18.json)通过逐文件内容校验。原始输入、评分规则与先前结果保留。等价性只覆盖这些批次，另外在 [TypeScript 别名组](type_aliases.md)核对了独立评分摘要。

随后补做调用位置的可达性复核。两个实参若都是字面量，局部变量读取为空，无法靠读取记录证明调用结构可达。[修复前](results/portable/call-site-before.json) Java、C 各有一处无条件返回之后的调用仍被标为来源完整。Java 反例还模拟了尚未通过编译器检查的编辑中代码。[修复后](results/portable/call-site-after.json)先核对调用块。两处均未决，两处可达对照保持完整。这四处额外复核与原 864 个问题独立，原六份答卷摘要均未变。计时表对应可达性补丁之前的版本。

## 复现

在当前仓库根运行以下命令。目标目录必须为空。回放纯源码、无须安装分析对象的工具链。原版复算时在上一个版本的独立检出中仅复制 `evaluation/quality/` 内新增的评测模块与对应 `controls/portable/`，用 `--original` 输出答卷。

```sh
python -B -m evaluation.quality.portable --out out/portable
python -B -m evaluation.quality.catalog 683 java
python -B -m unittest tests.test_portable_api tests.test_quality_portable tests.test_snapshot_cost
python -B -m evaluation.quality.benchmark ../previous .
```

按[前一轮的复现步骤](structural.md#性能和复现)和更早各报告在同一版本建立其余五组结果后运行以下命令。等价性检查的两组目录分别用两个待比较版本生成。它核对每份文件与清单、六组的分析器版本及两侧的全部证据摘要。不同规则、标签或逐项回答导致摘要变化时停止。

```sh
python -B -m evaluation.quality.portable_evidence out/proof out/advanced out/contextual out/lexical out/structural out/portable --out out/portable/facts.csv
python -B -m evaluation.quality.equivalent --before old/proof old/advanced old/contextual old/lexical old/structural old/portable --after out/proof out/advanced out/contextual out/lexical out/structural out/portable
```
