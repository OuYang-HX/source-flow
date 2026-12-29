# 0.15 跨函数取值与增量检视

同一个表达式在不同调用链上可能有不同取值。先在现有语法位置查询 `state`。如果答案依赖形参，`callers` 可以找出给定快照内的直接调用，`contexts` 可以沿这些调用逐条求出整数和布尔结果，保留不能解释的边界。实际选择哪个位置由调用方决定。

```python
from jstring import Inspector

source = b"""def gap(a,b): return a-b
def left(): return gap(2,5)
def right(): return gap(19,22)
"""
view = Inspector({"grid.py": source})
start = source.index(b"a-b")
fact = view.at("grid.py", start, start+3, facts="contexts")["facts"]["contexts"]
assert fact["complete"]
assert [row["value"] for row in fact["contexts"]] == [-3, -3]
```

在这个例子里，第二个实参始终比第一个实参大 3。分开合并实参的取值集合会制造不存在的组合。查询用一条调用链上的整组实参依次建立局部环境，先判定调用会不会被分支或短路操作跳过，再求解读点。每条链的 `calls` 从最近调用写到最外层，证据用文件和 UTF-8 字节区间表示。

## 使用边界

- 只考察给出的快照内已经解析的直接调用。结果以最外层无参数调用方被执行和局部正常控制流为前提。不能由 `complete` 推断所有运行时调用者都已提供。回调、反射、运行环境及外部输入的可信度仍需复核。
- 默认深度 6、最多 32 条路径、65,536 个工作计量单位、128 次展开和 192 个证据位置。递归、预算停止或无法确定的外层参数会使整体结果不完整，已证明的独立链可以保留。仅 `mayReach=false` 表示这条链有排除证据。无值、未观察或链缺席均不能替代排除证明。
- `review` 默认去除逐链值、字面量值和循环次数，比较使用完整事实。加入 `--include-values` 可看具体数值。面向模型的紧凑摘要只列出链数、深度、未解数和排除数等信息。不完整或带有额外环境假设的事实保留复核。
- `state` 和 `constraints` 在选择整函数时描述返回值。对同样可用作操作数的函数表达式，额外返回 `point="function-return"`。例如 `lambda: None` 返回空值，函数对象本身在 Python 中为真。普通函数声明保持原有接口。首次对所有函数加标记时，[旧基准拒绝比较](results/contexts/schema-contextbase.json)，100 个函数的前后两侧各增加一个字段。缩小到存在歧义的表达式后，沿用原验证程序逐字段比较。
- `Inspector.updated(files)` 始终接收完整的新快照。只向相同语法树、相同语言的单元传递已物化的局部绑定、控制流图、指令和到达定义。最多考察最近建立的 128 个单元，累计最多 65,536 个语法节点。未查询的单元不占当前配额。跨文件解析、调用索引、最终结论和上一个检视器都不转移。见[独立快照核验](snapshot_equivalence.md)。

## 调用链、路径和读写结果

| 数据与单位 | 结果 | 一并保留的限制 |
|---|---|---|
| [159 个快照，10 种过程式语法](context_oracle.md) | 在 112 个闭合且有值的读点，整体值集合匹配从 5 增至 112。闭合快照共 122 个，另 10 个全部路径排除。248 条可达链值和 30 条排除链均匹配 | 37 个开放快照都未声称完整，27 个仍能列明部分独立值。27 条不确定链和 13 条无关链没有多加断言 |
| [独立控制组](context_controls.md) | 65 个普通快照，97 条可达链值均相符。30 条排除链的证据从 24 增至 30。35 次跨文件更新与冷查询、历史回查一致 | 12 个预算快照都不完整，390 条值证明缺失。另 6 个快照原始标签把 94 写成 43，[初测和重放](results/contexts/control-audit.json)都保留 6 个差异，整组单列 |
| [289 个 Java 局部写入](uses.md) | 明确结论从 54 增至 191，其中 145 个必读，46 个无可达读取。原有确定结论无退步 | 82 个混合路径、14 个保护例和 2 个相关条件未决。另有[独立的 184 题](repeated_guards.md)。不将已读自动解释为可以移出检视 |
| [脚本级独立条件](script_oracle.md) | 首次盲测闭合组 246 / 248 正确，2 个未知。53 个保护例均保持未知。17 个扩展例中 13 个正确，4 个未知 | 扩展组重放为 14 个正确。环境组 2 / 8 仅在明确假设下正确。首次总耗时中位数从 66.54 增至 84.58 毫秒，复查从 8.37 增至 9.82 毫秒，326 次合计 |
| [原 ESLint 测试](condition_corpus.md) | 上游告警且只有一个 `if` 判断的样例中，旧 `guards` 为 0 / 103，新版 21 个无附加假设，1 个依赖标准环境，81 个未知 | 静默组 117 个中 1 个依赖环境，116 个未知。两组各有一处同样的源码，是否启用全局 `undefined` 不同。2 个位置不唯一，其他 86 个显式非 `if` 条件均未知。包装后的 7 个样例另列 |
| [上一版基础条件](primitive_oracle.md) | 可判定的 466 个样例由 460 个正确增到 464 个，保留原有 460 个，未新增错判 | 剩余 2 个未知，另有 18 个保护例。[逐项变化](results/contexts/comparison14.json)与首测分开保存 |

[另两份官方 lint 夹具](independent_lint.md)来自 Pylint 和 Go，初次对照含大量未知。Python 的一个匿名函数被评分适配器读成函数返回值，原始投影保留，不能用来证明条件方向。上游静默也不能当作独立反例真值。

## 契约与数值

只在材料明示的要求下检查。类型变化、浮点近似、循环次数较多，在一般程序中都可能符合预期。

| 查询 | 范围和结果 |
|---|---|
| [arguments](arguments.md) | Java、TypeScript、Go、Rust 中有 70 个兼容和 162 个不兼容的调用。另有含 Python 的显式形参区间，7 个在内、7 个在外。38 个未决要求全部保留。间接调用和未知外部约定仍需复核 |
| [promotions](promotions.md) | 312 份源码、352 次查询，215 个转换、17 个同型，84 个因位宽不明、36 个其他原因未决。使用明确机器模型的 60 次另计，公开默认查询不替用户选择机型 |
| [iterations](iterations.md) | 125 个循环有 69 个有限次数、12 个持续、44 个未知。301 次显式预算比较中 138 个在内、75 个超出、88 个未知。48 次预算内的 Python 判断依赖标准内建环境，仍然送审 |
| [representation](representation.md) | 95 个整数写法、133 个浮点格式归属，后者 78 个精确、55 个无法精确表示。另有 39 个未知。整数进制识别不等同于发现字符串解析错误 |
| [精确小数坐标](precision_contract.py) | 8 种语法、11 个格式选择，明确要求分数部分精确保留。330 次中 99 个精确、231 个需近似，均符合独立有理数预期。SQL 限 SQLite 语义。未外推到任意浮点计算 |

## 怎样阅读 CWE 矩阵

[957 行合并矩阵](results/contexts/overview.csv)保留[原始语法与场景登记](../cwe/catalog.md)，叠加有正反两种证据的[75 个局部练习组合](results/contexts/facts.csv)。新增 21 个组合，包括 C 和 C++ 的 [CWE-195](https://cwe.mitre.org/data/definitions/195.html) 已知常量、[CWE-686](https://cwe.mitre.org/data/definitions/686.html) 调用类型、[CWE-687](https://cwe.mitre.org/data/definitions/687.html) 显式区间、[CWE-834](https://cwe.mitre.org/data/definitions/834.html) 迭代预算和 [CWE-1339](https://cwe.mitre.org/data/definitions/1339.html) 精确小数约定。数值精度取 `(0,1)` 内的分数，独立用十进制长除法生成标签。迭代预算的单位是一次比较，同一循环可对应多个限额。

957 个编号中 6 个有场景计分，79 个只有语法练习，20 个只有局部分析练习，852 个仍开放。[逐类统计](results/contexts/census.json)列出 391 个在原目录明确点名的语言组合，其中 77 个有练习，314 个没有。禁止从上位类向下计数或把一个语言的结果推广到整个语言家族。这些计数只描述练习证据。

## 性能对照

[增量实验](edit_probe.md)用三种语言、三个文件规模、六种编辑和四轮顺序，形成每个事实 216 对编辑。首版与增加局部图复用、减少结果复制开销后的版本各跑六次，交替进程顺序。[48 组数据](results/contexts/paired-edits.json)的完整首遍响应、历史快照和复查均一致。表中每次先汇总 216 对更新，取六次的中位数，单位毫秒。每对计一次构造、4 个首查与 8 个复查。p95 是每批总时间的分位数。

| 查询 | 更新总量前 → 后 | 更新批次 p95 前 → 后 | 复查总量前 → 后 |
|---|---:|---:|---:|
| state | 1192.41 → 1054.20 | 8.71 → 8.27 | 63.62 → 70.52 |
| guards | 577.19 → 443.81 | 4.54 → 3.87 | 63.03 → 60.82 |
| callers | 2032.13 → 1599.59 | 14.05 → 13.36 | 124.18 → 116.11 |
| contexts | 2610.22 → 2180.86 | 17.07 → 15.85 | 124.01 → 114.53 |

`state` 复查合计增加了 6.90 毫秒。另一台 Linux 的[独立内存回收观察](results/contexts/gc-state.json)记录 216 对，更新复查合计 34.84 毫秒，其中回收 5.79 毫秒，冷构造后的复查合计 29.05 毫秒，其中回收 0.19 毫秒。该次观测只用于定位波动，表中未扣除任何暂停时间。

单次跨链查询的第一次优化[变慢](results/contexts/round1.json)，且遗漏部分实参证据。修订后九轮[首查中位数](results/contexts/round2.json)从 937.72 降到 673.56 微秒，复查从 32.68 降到 32.02 微秒，复查 p95 从 51.62 上升到 53.57 微秒。与 0.14 相比，[常规路径](results/contexts/timing-contextimpl.json)和[重复窗口](results/contexts/timing-contextimpl-repeat.json)各 24 次、整份响应相同。100 函数的一处改动中位数分别为 21.97 → 22.20 和 21.90 → 21.83 毫秒。首查 `state,constraints` 的 p95 在两个窗口都上升了，分别为 152.28 → 166.67 和 148.44 → 156.59 毫秒。没有全面加速的结论。

## 离线复核

只查询现有证据无需任何外部语料。下列命令分别展示原规则状态及补充契约、汇总、完整 CSV 和新一轮局部核验。输出目录须为空。若提供 `--conditions`，程序先核对[ESLint 输入和许可](condition_corpus.md)的原始字节，保持上游输入与程序分离。

```sh
python -B -m evaluation.quality.catalog 686 Java
python -B -m evaluation.quality.catalog
python -B -m evaluation.quality.catalog --csv
python -B -m unittest tests.test_quality_contextual
python -B -m evaluation.quality.contextual --out context-run
```

若要重算全部 75 个补充组合，先在同一引擎上生成 [0.13](README.md) 和 [0.14](advanced.md) 约定的完整结果，再运行以下命令。汇总与计时分开写入。[本版原始汇总](results/contexts/summary.json)保留各文件摘要。换用其他引擎版本需新建结果目录，不能覆盖初测文件。

```sh
python -B -m evaluation.quality.contextual_evidence first-run advanced-run context-run --out facts.csv
```
