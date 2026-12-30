# 0.24 · 作用域、对象分配与整数约束

在 [NIST SARD #111](https://samate.nist.gov/SARD/test-suites/111) 的 6 类 Java 场景上，仅给原位宽实验换用更完整的局部声明表，负场景送审数从 27,007 降到 26,299。13,592 个正场景仍全部在队列里。**只看直接命中仍会漏 25 个正场景**。改进来自变量归属，扫描规则、真值、场景归并和回退策略都沿用[原实验](../cwe/catalog.md)。该实验显式选用新的声明表。默认审查结果不变。

## 在源码中追问

- 选中一个 Java 标识符，用 `scoped_symbols` 查声明和读写位置。冒号式 switch 的多个标签可共享作用域，异常参数有单独范围。归属同一声明并不保证运行时经过初始化。遇到重叠的非法局部声明就保留不确定。依据为 [JLS 第六章](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.3)。
- 用 `allocation_contexts` 从一个 Java 读点反查实际接收者。遇到普通的直接分配时，以分配的具体类解析继承和重写，按调用次序送入实参。仅当调用者确定相关父类导入都给全时才传 `contract={"closedParentImports": True}`。该假设限于当前输入的父类，不能证明所有入口都出现了。参见 [JLS 15.9 和 15.12](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4)。
- 用 `inferred_constraints` 查询 Java 表达式在**正常求值**时，相对其静态类型还剩哪些额外的整数限制。考虑窄化存储、数值提升、位运算和部分调用。仅知道类型的全集时不充当有效收窄。跨 JSON 边界无法精确表达的数值也单列。参见 [JLS 第五章](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html)。
- 已有明确输入范围时，可用 [`finite_influence`](finite_influence.md) 问改变某一 Java 参数能否改变结果，用 [`native_updates`](native_updates.md) 或 [`go_updates`](go_updates.md) 追踪 C、C++ 或 Go 中一次整数更新。对 JavaScript、TypeScript、TSX 的 Number 位操作，可用 [`number_bits`](number_bits.md) 核对数学整数约定。输入域和机器模型均为外加假设。

```python
from jstring import Inspector

source = "class Panel { static int sample(byte count) { return count + 1; } }"
query = "count + 1"
start = source.encode().index(query.encode())
inspector = Inspector({"Panel.java": source})
answer = inspector.at("Panel.java", start=start, end=start + len(query),
                      facts="inferred_constraints")
print(answer["facts"]["inferred_constraints"])
```

这里表达式按 `int` 计算，参数存储在 `byte` 中，结果在 −127 到 128 之间。下面各组实验均只向解析器提供文本或向数值域提供整数，无需导入、编译或运行被检视代码。

## 固定候选的送审差异

共 28,881 例、46,177 个 Java 文件和 590,494 个初始匹配。按 `guarded` 口径，只对 49,362 个有指定真值的场景计分。每个场景最多入队一次，含 35,770 个负场景。下表的误报是负场景被送审，不能外推到真实 PR 的误报率。

| 处理方式 | 入队 | 负场景入队 | 负场景入队率 | 队列中正场景占比 |
|---|---:|---:|---:|---:|
| 固定 ast-grep | 47,669 | 34,077 | 95.27% | 28.51% |
| 默认数据流 | 42,385 | 28,793 | 80.49% | 32.07% |
| 选用位宽数据流 | 40,599 | 27,007 | 75.50% | 33.48% |
| 位宽数据流加作用域适配 | 39,891 | 26,299 | 73.52% | 34.07% |

[适配器](scope_replay.py)只替换算术查询的声明提供者，最多缓存最近一份局部声明表。71,734 次请求中复用 21,272 次。[相对位宽的逐场景转移](results/numeric/scope-marginal.json)记录了 391 例中的 732 行变化。入队净减少的 708 项为 CWE-129 的 366 项、190 的 184 项、191 的 92 项和 197 的 66 项。694 项在方法内，14 项跨文件。同文件辅助函数组没有净改善。`basic` 口径也减少 708 项。直接命中的标注行未新增损失，但仍只命中原协议所计的 4,740 / 10,137 行。两种计分粒度不可互换。

从原始规则算起，队列减少 7,778 项，负场景送审减少 22.83%。其中仅末一步的 708 项可归因于此次声明适配。此前按样例试过的规则变体仍留在[旧实验记录](../cwe/catalog.md)中，没有引入本轮前后对照。

## 首次测量和退步

[登记文件](numeric_lock.json)固定问题、判定器和引擎摘要。[早期结果](results/numeric/first.json)、[作用域对照](results/numeric/first-scope.json)与[对象对照](results/numeric/first-allocation.json)保留首次评分、前后顺序和时间。开发组与首次留出组分开。公开后这些题都属于回归集。

| 问题 | 开发组 | 首次留出组 | 额外条件与未决 |
|---|---:|---:|---|
| [局部声明准确归属](scope_oracle.md) | 44 → 111 / 111 | 43 → 117 / 117 | 另有 24 和 19 个保护位置，留出组的 2 个过度断言消除 |
| [接收者和调用链全部准确](allocation_oracle.md) | 30 → 198 / 198 | 24 → 198 / 198 | 各组另有 36 个开放问题、18 个部分可知、18 个压力问题 |
| [有额外约束的整数位置](bounds_oracle.md) | 49 → 58 / 58 | 21 → 35 / 41 | 留出组新增 15 个、保留 20 个、退步 1 个 |

- 非压力组 588 条已知调用链全部恢复。压力组仅恢复 568 / 756 条，162 条超出 32 个上下文，18 条超出 6 层深度，8 条达到 192 项证据预算。不会因返回部分结果就宣称完整。
- [整数留出组](results/numeric/bounds-blind-paired.json)的 35 个有效结果中有 14 个精确集合、18 个紧区间、2 个受输出格式限制的紧区间和 1 个偏宽集合。其余 6 个含 5 个未推导和 1 个缺少所需枚举。另有 15 个全集和 2 个格式保护位置未给出额外约束。4 个空域中仍有 1 个不应断言的结论，两版均有此问题。
- 把 `partition_state` 和新约束配对，按[上版题目](partitions.md)评分。留出组区间精确数 148 → 152，联合精确数仍为 144。开发和留出各组因把类型全集当收窄产生的 8 个过度断言均清零。
- [调用顺序回归](invocation_order.md)在开发中曾有 15 个错误到达判断和 6 个开放入口的过度断言。最终 216 题中 153 个精确、51 个保护、6 个部分可知、6 个跳过。这组已参与调试。
- [整数区间审计](results/numeric/image-audit.json)覆盖 3,456 个 Java 算术问题，其中 3,316 个紧界、60 个空域拒答、80 个只在已检查的点上未发现反例。另有 92,480 个四位小模型问题。缩小预算的 584 个问题中 261 个因预算拒答。小模型穷举不证明任意位宽的正确性。

## 其他语言与累计矩阵

C/C++ 更新得到 156 个条件结论、70 个保护和 2 个语法拒绝。Go 有 225 个相符、54 个未决，其中公开接口接受 264 项，9 项仅走内部结构化接口，6 项无效参数被公开接口拒绝。保留第一次组装中断前已相同的 19 份文件摘要和最早的 Go 字段名及原因差异。ECMAScript 面板 157 个精确、73 个保护。Java 有限域的 46 个已知问题合计 82 个参数，其中 52 个可改变输出、24 个在给定范围内不影响结果、6 个输入固定，另有 18 个保护问题。

[新增的定位规则](results/numeric/positions.yml)仅选取课堂表达式。56 个不同源码位置在 88 份约定下核对正反方向，给 CWE-192 增加 JavaScript、TypeScript、TSX，给 CWE-681 增加 C 和 C++。[累计矩阵](results/numeric/overview.csv)共 155 / 957 个编号有练习，79 个只到语法、70 个有专项事实、6 个有独立场景评分、802 个待补。10,527 个组合中 666 个语法例对、330 个专项事实、6 个独立计分、263 个只对所选构造不适用、9,262 个待补。比上版增加 5 格，没有增加独立计分编号。

## 性能与复算

三套环境的[逐批记录](results/numeric/verification24.json)保留全部测量。早期前向首次查询合计，271 个词法问题由 17.47 增到 23.23 毫秒，540 个调用链问题由 198.77 增到 440.19 毫秒。两项都应按需选择。

`state` PR 面板在并行负载下 192 对中位数 22.427 → 22.613 毫秒，P95 为 31.671 → 37.116 毫秒。前后两批各 96 对的 P95 方向不一致。移开后台全量回放后再测 96 对，中位数 20.553 → 20.648 毫秒，P95 为 25.478 → 25.126 毫秒。十种检视方式的额外对照每种各 480 对，保留并行和隔离两种环境。不能凭后一次测量排除并发时的尾延迟风险。

下表为完整语料进程内的单次秒数，含匹配和合并。相邻列运行时的系统负载并不相同。

| 平台 | 默认 | 位宽 | 位宽加作用域 |
|---|---:|---:|---:|
| Linux A | 419.851 | 454.999 | 432.291 |
| Linux B | 719.196 | 758.516 | 746.092 |
| Windows | 1218.487 | 1138.952 | 1149.175 |

三机在登记引擎上各通过 1,961 项测试，217 份历史证据按[固定比较方式](replay_compare.py)一致。加入可重放面板后各通过 1,988 项，32 份新结果的摘要一致。复算首答请使用[对应引擎](https://github.com/OuYang-HX/source-flow/commit/5256e028f3a1e8609fda17c3b952c99dc1accdb6)和本版报告脚本，使用新的空目录。原始归档、ast-grep 及语法库见[位宽实验](storage.md)。

```sh
python -B -m unittest tests.test_numeric_release
python -B -m evaluation.quality.catalog 192 TypeScript
python -B -m evaluation.quality.numeric --out work/numeric
python -B -m evaluation.cwe.replay --juliet "$JULIET_JAVA_ZIP" --ast-grep "$AST_GREP" --out work/standard
python -B -m evaluation.quality.integer_replay --juliet "$JULIET_JAVA_ZIP" --ast-grep "$AST_GREP" --base work/standard --out work/integer
python -B -m evaluation.quality.scope_replay --juliet "$JULIET_JAVA_ZIP" --ast-grep "$AST_GREP" --base work/standard --integer work/integer --out work/scope
```
