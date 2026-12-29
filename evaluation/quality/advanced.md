# 0.14 从已有命中继续追问

把 ast-grep 的原始记录留在输入里。下面的小例子比较两个函数调用之间的位置交换，最后从读取点向上找实参。分析只读这份源码，没有执行示例函数。

```python
from jstring import Inspector

text = """def width(tile, gap):
    return gap+1

def layout(left, right):
    return width(right, left)

def page():
    return layout(9, 6)
"""
start = text.encode().index(b"gap+1")
view = Inspector({"panel.py": text})
answer = view.at("panel.py", start, start+3, facts="slice,callers")
for edge in answer["facts"]["callers"]["edges"]:
    span = edge["argumentByteOffset"]
    print(text.encode()[span["start"]:span["end"]].decode())
```

上游依次出现 `left` 和 `9`。[`callers`](caller_oracle.md)只枚举显式快照里的直接调用和局部操作数依赖。它没有证明所有运行时调用都已出现，也没有证明参数一定取到 9。缺失入口、间接调用和递归必须保留边界。声明身份按文件和完整源码位置核对，跨文件移动时分别映射调用方和被调用方的字节范围。

用自己的二元表达式选择器时，可以交给命令行整条原始匹配。下面的 `matches.ndjson` 已由调用方产生，`--match` 无需额外捕获。若希望查某个单独的操作数，仍然使用 `--capture` 或 `--bindings`。

```sh
python -B -m jstring annotate --match --facts shifts --check-operator Panel.java < matches.ndjson
```

输出条数和顺序保持不变。见[运算符适用性](operator_trial.md)。`--check-operator` 只用于位移或商余，不会从输出里删掉某个位置。查询结果只在当前 `Inspector` 内复用。局部专项查询共享最多 128 条记录。上游调用有独立的边数、工作量、深度和缓存权重限制。普通 `--facts all` 仍选 16 项，新增专项均需主动选择。

## 按查询核对

[详细计分摘要](results/advanced/summary.json)保留分母、未知和每份逐例文件的内容摘要。[教学标签](observations.md)只用于对应的求解子问题。下面的数字不可跨组相加。

| 分析 | 原对照和新结果 | 剩余边界 |
|---|---|---|
| [调用方](caller_oracle.md) | 同一批 234 条上游实参边，直接查询 119 条，逐层反查 234 条。134 个有正边的快照，边集合完全相符的从 69 增到 134 | 149 个快照含 40 个开放快照，全部保持不完整。208 条反向对照和 20 条未定边未产生额外断言 |
| [分支](guard_oracle.md) | 六种语法的 420 个完整条件，原 `state` 证明 36 个，有限域证明 420 个。4,956 组布尔输入含提前退出 2,784 组 | 涉及动态参数的 192 个判断依赖布尔域假设，普通 PR 中仍送审 |
| [独立原语](primitive_oracle.md) | 封存的 466 个有真值位置，原型 178 个正确，第二版 460 个正确，保留原有 178 个 | 6 个 JavaScript 未知，18 个保护项未转成断言。另有 20 项已观察的探索集，15 个有真值的位置从 8 个到 15 个正确，单列 |
| [绑定](binding_trial.md) | Pylint 的 90 个警告中，初始化分析命中 9 个，叠加 Python 词法证据后命中 17 个 | 73 个未知。127 个静默位置中，附加提示仍为 4 个，有明确赋值依据的从 11 增至 31 个，92 个仍未知 |
| [Ruff F823](lexical_corpus.md) | 留出夹具 5 个警告，原查询 3 个，词法绑定 5 个 | 只有 4 份不同的警告函数文本。静默位置 2 个有赋值依据，13 个未知，不能据此估计总体误报率 |
| [SQL](sql_logic.md) | 194 个确证结果中有 104 个整数、60 个 NULL、30 个零行 | 24 个未知、3 个解析缺口。没有连接或操作数据库 |
| [体系结构](architecture.md) | 38 个显式文档对照中，13 个偏差、13 个符合、12 个未知 | 一项确定偏差仍含未解析分支。目录投影只用完整的 12 个偏差和 13 个符合 |

## 完整锚点和额外命中

同一套新的[中性语法选择器](results/advanced/syntax/)用于五组共 3,117 份教学输入，3,115 份精确命中目标位置，两个未中的均为未评分控制。下表所有有二分真值的位置在各自明确的假设下，都命中了正例，反例均被移出该专项队列。该组是开发集，保留[每一份匹配和判断](results/advanced/syntax/observations.jsonl)。在未获评分的位置上，无论是否能得出别的结论都没有补造反向标签。

| 子问题 | 正例 | 反例 | 未评分 | 其中已命中但未知 | 其他命中 | 第一轮仍送审的其他命中 |
|---|---:|---:|---:|---:|---:|---:|
| [位移计数](shift_counts.md)超出约定位数或为负 | 732 | 390 | 29 | 29 | 990 | 990 |
| [完整整数除法](quotients.md)可能舍去分数 | 257 | 187 | 504 | 60 | 388 | 388 |
| [参数约定](arity.md)不匹配，含关键字绑定 | 34 | 30 | 30 | 30 | 2 | 0 |
| 有可达输入且布尔条件恒定 | 288 | 108 | 24 | 0 | 1,386 | 24 |
| [单计数器或固定条件循环](loop_progress.md)持续 | 84 | 321 | 99 | 97 | 1 | 1 |

[后续的运算符分流](operator_trial.md)独立检查第一轮 3,477 个二元表达式位置，原始清单不变。位移和商余额外命中中 990 和 388 处均属其他运算符。另有两处未评分的保护输入分别是加法和乘法，也标记为其他运算符。所有进入分析的结果逐字段相符。这两类共 1,380 个标记只表示本次无需进行数值检查，没有误报真值。

## 目录投影

原始 [CWE 5.1 清单](../cwe/catalog.md)的 957 个现行编号中，85 个有词法或场景练习。[0.13](README.md) 扩展了 7 个局部事实编号。本轮再增加 9 个，共计 101 个有某类练习、856 个仍无练习。新旧引擎可在同一个 Git 快照里依次运行两份评测器，然后核对[补充表](results/advanced/facts.csv)和[口径](results/advanced/coverage.json)。补充表总共 54 个「编号 × 语法」组合，不改原有 672 个语法或场景组合，也不提高六个 Java 场景的成绩。

- [CWE-685](https://cwe.mitre.org/data/definitions/685.html) 仅按给出的参数个数是否超出声明允许区间计。Python 中还有 7 个写在允许数量内、但关键字绑定不合法的例子，直接使用绑定失败会把这 7 个数量反例也送审。JavaScript 单侧样本不列入双侧表。
- [CWE-835](https://cwe.mitre.org/data/definitions/835.html) 只含两种语言的有限计数循环和固定守卫。程序是否能到达循环，以及其他环境能否打断循环，均在此假设之外。
- [CWE-1335](https://cwe.mitre.org/data/definitions/1335.html) 只给出位移计数范围和语言语义。掩码或超过位宽在部分语言中合法，仍需从设计意图判断。C 和 C++ 仅有未知对照，不计。
- [六项设计约定](architecture.md)在 Java 和 Python 中分别要求正反证据。仅有跨文件调用图无法验证设计，必须另外提供明确职责、阈值或许可。推断出的层级、未说明的策略和未解析的调用不作为完整结论。

## 性能

Linux x86-64，Python 3.13。每份默认路径的测量各用八轮交替独立进程，每进程预热后做三次计时。每份报告中基准和候选各有 24 次结果，全部对照响应摘要。下表是同机中位数，单位为毫秒，含新建快照。PR 负载为 100 个函数中修改一个。表格三行分别引用完整记录，首轮保留。

| 测量 | 300 个状态与范围查询 | 300 个可达性查询 | PR 增量检视 |
|---|---:|---:|---:|
| [第一台首轮](results/advanced/timing-advbase.json) | 145.090 → 145.734 | 130.963 → 130.081 | 21.970 → 21.587 |
| [第一台复测](results/advanced/timing-advbase-2.json) | 145.521 → 144.620 | 128.746 → 130.554 | 22.228 → 21.977 |
| [第二台](results/advanced/timing-advbase-alt.json) | 247.453 → 249.345 | 223.565 → 224.955 | 41.278 → 41.379 |

首轮可达性 p95 从 135.748 增至 149.547，复测从 148.471 增至 149.730，第二台从 234.455 增至 238.204。保留尾部波动，不能保证所有环境都没有额外延迟。[七轮运算符对照](results/advanced/operator-timings.json)中位数首次从 508.118 降至 496.856，同快照复查从 63.748 降至 61.778。两种测量的负载和单位样本数量不同。

## 离线复现

第一条只需项目依赖。完整复现另需预置 0.13 [四套固定输入](README.md#性能和复现)、[Ruff 三份原文件](lexical_corpus.md)、SARD #111 Java 包、ast-grep 0.51.4 和[额外语法包](../cwe/grammars.py)。输出目录应为空。外部用例只作文本输入，不加载被检项目依赖。

```sh
python -B -m evaluation.quality.advanced --out sandbox
python -B -m evaluation.quality.replay --fixtures "$FIXTURES" --juliet "$JULIET_JAVA_ZIP" \
  --ast-grep "$AST_GREP" --out previous
python -B -m evaluation.quality.advanced --fixtures "$FIXTURES" --ruff "$RUFF_FIXTURE" \
  --ast-grep "$AST_GREP" --out extended
python -B -m evaluation.quality.advanced_evidence previous extended --out facts.csv
python -B -m unittest tests.test_quality_extended_evidence
python -B -m evaluation.quality.benchmark "$OLD_SOURCE_FLOW" .
```

[汇总文件](results/advanced/summary.json)中列出可重建的 31 个证据文件摘要。仓库只保留复算覆盖所需的子集、逐条语法账本和性能对照。机器计时写入各自的 `measurements.json`，不参与结果指纹。
