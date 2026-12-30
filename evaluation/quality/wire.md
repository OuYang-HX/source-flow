# 为每个候选位置选择一个问题

已有 ast-grep 命中记录、同一批只想看一种事实时，可直接用 [annotate](../../README.md#批量回放-ast-grep-记录)。假如需要逐项选择不同事实或前提，把每项要查的表达式按 UTF-8 字节区间交给 `source-flow decide`。这个入口读取显式给出的源码文件，全程只解析源码。

## 一次运行

在空目录里创建 `tile.py`，内容为 `width = 17 + 6`。把以下三行保存为 UTF-8 文件 `questions.ndjson`。第一行查值，第二行故意保留过期文本，第三行查询同一位置的语法。

```jsonl
{"file":"tile.py","start":8,"end":14,"fact":"value","text":"17 + 6"}
{"file":"tile.py","start":8,"end":14,"fact":"value","text":"17 + 7"}
{"file":"tile.py","start":8,"end":14,"fact":"syntax"}
```

```sh
source-flow decide tile.py --window 2 < questions.ndjson
```

可用 Linux shell 或 Windows 命令提示符的输入重定向。模块入口是 `python -m jstring decide`。每行输出含原始行号 `line`，以及由 `reason`、`answer` 和 `diagnostics` 组成的 `decision`。

- 第一行得到 `solved`。`decision.answer.facts.value.value` 为整数 23。
- 第二行得到 `invalid_input`，无答案。诊断为 `text differs from selected source`。
- 第三行仍得到 `solved`。行号是 3，前一行的错误不会把定位信息错配给下一行。

实际接入时，用匹配记录中的 `file`，从选中的捕获取 `range.byteOffset.start`、`range.byteOffset.end` 和 `text`。区间从 0 开始，含起点、不含终点。建议始终传入原文片段，并让匹配与查询使用同一份源码快照。文本校验只检查该片段，无法发现它周围的内容发生了变化。

## 契约、批次和预算

每行必须是单独的 JSON 对象，字段限 `file`、`start`、`end`、`fact` 以及可选的 `text` 和 `contract`。`fact` 只接受一个事实名称。`contract` 是 [Inspector.decide](decisions.md) 使用的显式 JSON 对象。内部声明路径相对于工作目录。行内路径只在本次快照中解析，不能用它们读取新的源码。多文件查询要在命令行一起列出所有必要文件。`--lang` 会覆盖全部文件的语言，混合文件通常按后缀推断。`--java-index declarations` 可切换 Java 声明索引。

| 限制 | 达到边界后的行为 |
|---|---|
| 每行 128 KiB，LF 或 CRLF 不计入 | 超长行分段读到下一行，保留一个错误结果 |
| 契约值 64 KiB，包含原始转义和内部空白 | 超出、重复键、浮点、无效 UTF-8、未知字段都拒答 |
| 窗口 1 至 2048 行，默认 256 | 跨窗重建 Inspector，评估器与全部源码和语法树仍在。空行和错误行也计数 |
| 每批最多 32 行，不能跨窗 | 保持顺序。可能等到一批满或文件结束才输出，管道调用方应持续供给数据并及时消费输出 |

只有 `solved` 表明当前事实在给定前提下有完整答案。它可能是一个否定结论，也可能仅在契约成立时适用。`invalid_input`、`invalid_source`、`unsupported`、`indeterminate`、`exhausted` 都要保留给调用方处理。窗口改变可能重置部分局部预算，不能假设所有查询都跨窗口等价。批处理参数、必要输入文件等问题会导致整次命令失败。求解器内部的意外异常仍向外传播。使用管道时还要核对命令退出状态和输出行数。

## 既有 PR 接口的值变化

[对应修复](../../jstring/review.py)把字面量列表和对象的成员类型一同参与比较。例如 `shade = 1` 改成 `shade = True`，返回表达式仍是 `[shade]`。旧版已要求检视，理由只有 `scope-changed`。新版增加 `value-changed`。字面量里的 `file`、`line`、`byteOffset` 仍是普通字段。这是一个已知差异的回归检查，没有新增可排除的候选。

## 实测范围

[预先固定的输入](wire_plan.md)由十一种语法组成。每份 38 行，有 34 条完整答复、1 条不支持、3 条输入错误。真实模块入口各测三种窗口，逐一核对 38 行。再把相同输入重复 32 次测 1,216 行，观察处理重复提问的开销。先逐项比对答案，再核对每个测量样本的完整输出字节。每组 12 次时间和 4 次独立分配峰值，P95 使用最近秩。峰值是 Python 跟踪分配，只保留输出摘要。

| 设备 | 行数 | 窗口 | 中位 ms | P95 ms | 分配峰值 KiB |
|---|---:|---:|---:|---:|---:|
| Linux A | 38 | 1 | 4.220 | 5.219 | 147.6 |
| Linux A | 38 | 32 | 3.483 | 5.211 | 176.3 |
| Linux A | 38 | 256 | 3.635 | 4.030 | 171.1 |
| Linux A | 1,216 | 1 | 79.105 | 101.225 | 341.9 |
| Linux A | 1,216 | 32 | 51.695 | 61.588 | 527.2 |
| Linux A | 1,216 | 256 | 46.791 | 56.532 | 517.8 |
| Linux B | 38 | 1 | 7.616 | 8.035 | 147.8 |
| Linux B | 38 | 32 | 6.210 | 6.876 | 176.2 |
| Linux B | 38 | 256 | 6.307 | 6.784 | 172.0 |
| Linux B | 1,216 | 1 | 153.946 | 170.465 | 342.2 |
| Linux B | 1,216 | 32 | 96.441 | 106.672 | 528.5 |
| Linux B | 1,216 | 256 | 89.428 | 92.113 | 518.5 |
| Windows | 38 | 1 | 7.218 | 9.540 | 148.1 |
| Windows | 38 | 32 | 6.513 | 10.530 | 177.5 |
| Windows | 38 | 256 | 6.100 | 7.683 | 171.9 |
| Windows | 1,216 | 1 | 113.211 | 134.610 | 344.2 |
| Windows | 1,216 | 32 | 75.336 | 76.203 | 531.2 |
| Windows | 1,216 | 256 | 69.343 | 76.377 | 521.0 |

在 1,216 行、默认窗口下，Linux A、Linux B 和 Windows 的中位数分别为 46.79、89.43、69.34 ms。测量含读取样例、创建快照、解析、求解、序列化和摘要，依赖已事先加载。批次重复使用 11 个小文件，无法据此预测新文件占比很高的项目吞吐或常驻内存。

Linux A 另测 192 对指定 `state` 的增量检视。中位数 19.178 → 19.174 ms，P95 为 24.721 → 25.463 ms。 这 192 对只统计常用的一个文件内百个小函数改动一个的路径，未包含上方的进程间输入输出。

[分组结果与存档](results/wire/)提供校验摘要、全部计时和分配读数、旧版回放与跨平台核对。

```sh
python -B -m unittest tests.test_decide_cli tests.test_decide_examples tests.test_review_literals tests.test_wire_cost tests.test_wire_release
```
