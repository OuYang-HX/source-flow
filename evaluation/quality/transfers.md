# 按指定入口反查实参来源

从一个接收形参开始，判断沿已解析的直接位置调用和局部赋值，原始来源是否为指定的入口形参。适用于 PR 检视里已有两个角色、希望核对调用链的情况。`all-copies` 表示所有列出的结构路线都复制该参数，`mixed` 表示只有一部分，`no-copy` 表示都来自别处。`unknown` 留给人工或模型复核。该结论不能说明某个输入是否受外部控制。

```python
from jstring import Inspector, Request
source = b"""def dot(ink): pass
def stroke(shade):
    dot(shade)
def lesson(color, pen):
    stroke(color)
    stroke(pen)
"""
def span(name):
    start = source.index(name)
    return dict(start=start, end=start + len(name))

file = "drawing.py"
view = Inspector({file: source})
query = Request(file, **span(b"ink"), fact="input_transfer",
                contract={"entry": dict(file=file, **span(b"color"))})
decision = view.decide(query)
assert decision.reason.value == "solved"
result = decision.answer["facts"]["input_transfer"]
assert result["comparison"] == "mixed"
assert sorted(r["relation"] for r in result["routes"]) == ["entry", "other"]
```

题目要求 `color` 始终传给 `ink`。两条路径都经过 `dot(shade)`。只有一条来自 `color`，另一条来自 `pen`。查询使用原始 UTF-8 字节半开区间。示例中这两个标识符分别只有一个声明位置，实际调用要用语法位置。`routes` 保留每一次调用、位置参数序号、局部复制和来源。沿途若遇到字面量，仍保留其上游调用，`caller` 步骤不会把更早的实参误作字面量来源。多处调用可能产生相同的来源位置，不能直接去重。

## 适用范围

* 十种有形参和直接调用的语法。Java 使用可解析的静态方法。C、C++、Go、Rust 复用有限的按值传递检查。SQL 没有加入本次实验。类型、隐式转换后的值、共享对象内容、控制依赖、调用是否实际到达和框架分派都需要额外判断。
* 显式提交完整快照和两个不同函数的形参声明。调用方负责声明入口边界。候选语言组存在未解调用、循环回到入口、未知局部写入、无法追到入口、运算或未经建模的转换时，都可能弃答。即使未解调用与所选参数无关，也会有影响。
* [JavaScript 的 arguments 映射](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Functions/arguments)允许部分写入影响形参。相关语法只要出现这种潜在访问就保守弃答。[TypeScript 类型断言](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html#type-assertions)与 [Java 强制转换](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.5)语义不同。本次对显式转换及断言都不出复制证明。
* 每次最多 6 层调用、32 个相关函数、256 次反向调用边遍历、每条 48 步、8,192 单位查询工作、64 条路线和 256 个输出位置。共享的调用索引另有文件、语法节点和调用点预算。达到上限回报 `exhausted`，不支持则为 `unsupported`，二者都不保留半截路线。契约或源码问题可分别返回 `invalid_input`、`invalid_source`。默认 PR 路径不调用这项分析。

## 证据与增量

[验证计划](transfer_plan.md)先固定引擎和[独立登记](transfer_cases.md)，按十种语法重复同一套 12 道计分和 4 道保护设计。不同语法复用了场景，不能当作 160 种独立需求。登记脚本入库时只改登记文件路径。单测还原这处改动后核对原始摘要。

| 同一批 120 个位置 | [0.38 旧答](results/transfers/previous.json) | [0.39 首答](results/transfers/raw.json) |
|---|---:|---:|
| 列出的调用链与起源位置组合 | 160 | 170 |
| 与登记 170 条一致，按重数比较 | 150 | 170 |
| 该题全部位置与登记一致 | 110 | 120 |
| 自身协议报告完整 | 20 | 120 |

旧版 `argument_sources` 以开放形参或字面量终止，其中 100 题虽不完整，仍列对了所有登记位置。另有 10 题在中途即遇到字面量，按旧约定已经完整，在新任务中需继续向上列出调用者。因此不能把两列“完整”的差异当作准确率提高。旧接口没有指定入口的判定，回放与原答逐条相同。

[新结果](results/transfers/observations.json)有 50 题全部复制、50 题没有复制、20 题混合。40 道保护题中 10 道确认了覆盖后实际来源，其余 30 道因运算或递归弃答。反序、同批复问和 `assess` 一致。[额外的 ast-grep 核验](formal_locator.md)每种语法一次批量定位，610 个命中内包含 320 个登记角色，另有 290 个未指定角色的形参。位置命中无法给出角色。

[CWE-1475](https://cwe.mitre.org/data/definitions/1475.html)还要求判断接收者是否缺少必要的安全相关状态。这里仅核对课堂约定的特定通道。在每条调用链都必须原样转交指定色号、其他来源不允许替代的约定下，70 题有违反、50 题无违反，条件判定错误和漏判各 0。没有这个约定，120 题全部保留。新增的是[十个条件证据单元](results/transfers/facts.csv)。有至少一项练习的编号 191/957，其中 106 项最高为条件事实、79 项为语法、6 项有公开计分。其余 766 项没有练习。此次未修改扫描规则，未增加公开集评分。

## 固定计时

[协议](transfer_cost.md)和[全部计时](results/transfers/timings.json)保留 24 组、每组 2 次预热与 16 次实测。表中为没有额外函数、每层一个调用点的查询中位毫秒。首次包括首次构建调用索引，另计构造视图，不含进程启动和读盘。

| 环境 | 一层首次 | 一层复问 | 六层首次 | 六层复问 | 六层换入口形参 |
|---|---:|---:|---:|---:|---:|
| Linux A | 0.278 | 0.069 | 0.904 | 0.149 | 0.135 |
| Linux B | 0.429 | 0.116 | 1.560 | 0.258 | 0.245 |
| Windows | 0.466 | 0.112 | 1.505 | 0.233 | 0.210 |

三端各有 12 组可解、6 组输出超限、6 组深度超限。三层、每层三处调用时，27 条路线要重复输出大量相同证据。未完成问题的耗时单列。

[`state` PR 对照](results/transfers/verification39.json)每类在 Linux A 顺序执行八组、共 192 对。0.38 到 0.39 的 PR 中位数 20.590 → 20.591 ms，P95 为 25.279 → 24.837 ms。`state,constraints` 首查中位 138.258 → 138.315 ms，P95 为 157.582 → 158.470 ms。`reachability` 首查中位 125.283 → 124.802 ms，P95 为 141.819 → 143.376 ms。两项 P95 增加。这些微型工作负载无法预测大仓库吞吐。

## 复现

使用 `python -X utf8 -B -m unittest tests.test_transfer_cases tests.test_transfer_cost tests.test_transfer_release` 重算登记、首答、原始计时、历史记录及证据表。设置 `SG` 指向 ast-grep 0.51.4 绝对路径、`CWE_GRAMMARS` 指向已核对的语法归档，在仓库根目录执行以下代码可以复查真实查询和定位。

```python
import os
from evaluation.quality import transfer_study
cells, observed = transfer_study.evidence(live=True, binary=os.environ["SG"])
assert len(cells) == 10 and observed["after"]["routes"] == 170
```

[之前 323 份记录](results/transfers/prior39.json)与早期位置和评分相符，0.37 的混合题原始偏差继续保留。0.38 在托管 Windows 检出时曾因换行转换导致验证计划摘要不符，现对质量协议和测试文件使用 LF，保留原收据和校验算法。
