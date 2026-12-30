# 0.32 大批量源码查询和 Rust 试验

当前建议是继续用常驻的 Source Flow 进程做 PR 检视，保留已有 ast-grep 规则。按需输入改动文件、相关定义和受影响的未改动调用点。命中很多时分批查询并直接消费 NDJSON。需要跨越大量 Java 方法体寻找被调方时，再考虑按声明计量。下面的测量把完整率、同等工作量下的成本和不同阶段的成本分开。

## 怎么用

仓库根目录的中性绘图示例可直接重放，无需 JDK 或目标项目构建。

```sh
source-flow annotate --capture WIDTH --facts state,constraints \
  --java-index declarations --window 256 \
  examples/dataflow/Panel.java examples/dataflow/Layout.java \
  < examples/dataflow/matches.ndjson
```

```python
from pathlib import Path
from jstring import Inspector

folder = Path("examples/dataflow")
files = {f"examples/dataflow/{name}.java": (folder / f"{name}.java").read_bytes()
         for name in ("Panel", "Layout")}
view = Inspector(files, java_index="declarations")
with (folder / "matches.ndjson").open(encoding="utf-8") as stream:
    for record in view.annotate(stream, captures="WIDTH", facts="state,constraints", window=256):
        print(record["analysis"])
```

前三处宽度依次为 4、7、3，最后一处只能确定在 3 到 10 之间。生产接入仍要保留错误、未决、预算耗尽和无法对齐的记录。只传改过的文件可能漏掉实际依赖。这里的窗口只分批处理记录，所有窗口可见同一组显式源码。

| 选项 | 作用 | 边界 |
|---|---|---|
| 默认 `java_index="syntax"` | 每个直接调用语言组上限为 4,096 个文件和 200,000 个语法节点 | 超限时不使用部分索引，相关 `state` 查询保留 `call-index-limit` 证据 |
| `java_index="declarations"` | 仅对 Java 直接调用改为 200,000 项声明表预算，替代原文件数及语法节点限制 | 先建完整表再计费，未限制读取、解析、首次建表和总内存。歧义及缺失信息仍会使查询未决 |
| `window=N` | `annotate` 每处理 N 条输入重建局部查询缓存，允许 1 到 2,048。未指定时沿用原查询对象 | 重置单位、类型等局部索引配额，原先因累计预算未决的答案可能变化。函数内预算、源码快照、语法树、符号表和已缓存的成员绑定保留 |
| `review --max-files` 和 `--max-bytes` | 对 Git 两版输入单独设限，默认 256 个路径、共 8 MiB | 这两个限制不能用声明预算或查询窗口解除 |

`Evaluator`、`Inspector` 和 `review` 接受 `java_index`。CLI 对应 `inspect`、`review` 和带 `--facts` 的 `annotate`。`--window` 只用于带事实选择的 `annotate`。声明计费包括根、类型、嵌套及继承标记、字段、方法、普通和静态导入。每个已存入表的同名候选都计入。不会因为记录只来自某个包就跳过其他候选。更新快照时重建 Java 声明表，磁盘缓存也区分策略。

## 同等问题和相同答案

[0.31](https://github.com/OuYang-HX/source-flow/commit/22ff3f318e7bf6c71825e3e524ab03512f9d4ecf) 对照[本轮引擎](https://github.com/OuYang-HX/source-flow/commit/dbdad2690fcd5a1464d3dd18f0740ed7afd644d2)。默认策略，Linux A，8 组平衡顺序共 192 对。表中为毫秒，中位数 / P95。首次对照并行运行两组计时，同时有历史回放任务。因首查 P95 增加，追加固定在一个逻辑 CPU 上、各组依次执行的复测。两次均保留所有样本。无一组用计时结果决定是否接受某个语义答案。

| 场景 | 首轮 0.31 | 首轮 0.32 | 复测 0.31 | 复测 0.32 |
|---|---:|---:|---:|---:|
| 单个 Python 文件 100 个函数，编辑一个 | 22.107 / 31.455 | 22.036 / 29.622 | 20.719 / 26.437 | 20.715 / 25.056 |
| Java、TS、Python 合计 150 个文件 300 处，`state,constraints` 首查 | 145.566 / 180.573 | 144.353 / 188.747 | 140.251 / 164.193 | 138.855 / 161.090 |
| 同快照再查 | 7.348 / 10.390 | 7.410 / 10.358 | 6.612 / 9.768 | 6.518 / 9.436 |
| 同位置 `reachability` 首查 | 132.483 / 165.537 | 131.648 / 166.015 | 126.931 / 146.525 | 126.272 / 145.206 |

首轮的部分 P95 上升未在复测中出现。小改动检视的中位数基本持平。两个执行安排之间有环境差异，不能断言是某一个因素导致。

独立的 [PR 练习](pr_scale.md)在 Linux B 对照 [0.32 候选引擎](https://github.com/OuYang-HX/source-flow/commit/595d9ca898afcfad4308b941b0d1d38bd2038289)。后续调整仅将连续前导点、网络共享等特殊路径的后缀识别交还 `PurePath`，未把候选数据登记为最终引擎重测。500 个 Java、TS、Python 小文件共 19,391 字节，固定 36 个 `TITLE` 命中。在 42 次配对里，每次改动一个被调用的 Java 辅助函数，4 个位置受影响，另有 6 个未决，完整报告、证据和待复核分页逐次一致。中位数从 33.749 到 25.606 毫秒，P95 从 37.649 到 28.352 毫秒。七种编辑场景的每轮合计中位数从 238.982 到 178.719 毫秒。

这组测量从已经读入内存的两份源码及匹配记录开始，包括建立新快照、影响判定与待复核分页，未计 Git、扫描、进程启动、磁盘 I/O 或模型。优化包括按需建立 Java 符号表、减少路径处理和分组开销。没有单独拆分每项贡献。需要真实启动成本可查[三平台流水线](batches.md)。

## 查询数量上升后会发生什么

[多文件实验](view_scale.md)使用相同的候选引擎，在 Linux A 合用声明索引和 256 条窗口。5,000 个 Java 小文件共约 2.6 MB。计时包括单线程 ast-grep、源码读取、快照、首次求解和序列化。

| 查询 | 0.31 正确 / 总数 | 候选正确 / 总数 | 总时中位数 | 单次峰值 RSS |
|---|---:|---:|---:|---:|
| 只扫一个文件，提供全量定义 | 2 / 4 | 4 / 4 | 463 → 442 ms | 见分组记录 |
| 扫描全部 | 1,024 / 10,000 | 10,000 / 10,000 | 2.506 → 8.854 s | 288.8 → 354.3 MiB |

密集组候选得到 7,500 个精确值和 2,500 个符合预期的区间。原方案有 7,952 处耗尽单位预算，另有 1,024 处未解出直接调用。新增工作量显著，不能用两列时长推断同等精度下的吞吐。其余档位也有时间或内存增加。输入只是同一组小型绘图方法的重复，不代表复杂项目的文件分布。

[另一组记录](results/scaling/stream32.tar.gz)在 Linux B 固定候选、窗口和顺序，只比较逐条序列化与收集为列表。每档六轮独立进程，不计扫描、启动或事后校验。计时从构造 `Inspector` 至缓冲输出关闭，包含计算输出摘要。进程峰值 RSS 包含导入和输入。5,000 文件组的 10,000 条答案及输出字节摘要逐轮一致，逐条消费的峰值中位数为 175.78 MiB，列表为 294.11 MiB，配对节省中位数为 40.24%。耗时分别为 12.48 和 13.42 秒。窗口边界的弱引用诊断不衡量共享求值器占用。JSON 数组输入仍需完整读入。

## 哪些环节值得用 Rust

- [活跃变量求解器](rust_flow/README.md)把不支持、预算耗尽和内部故障分开。0.32 默认实现采用 Python 的区间二分查找和位集，对重叠区间保留原规则。最终一轮 Rust 原型对优化 Python 的公开接口配对比值中位数为 1.17 倍，直接内核为 2.04 倍。短函数收益很小，部分尾延迟增加。Rust 仍是独立实验，未增加主包的构建依赖。
- [共享语法树](drawing-ast-bridge/README.md)在同一 Rust 进程使用 `ast-grep-config` 与 `ast-grep-core` 0.51.4 读取原 YAML。500 文件、1,000 命中时，匹配加局部结构提取的中位数从重解析命中文件的 118.776 降到 88.081 毫秒。只在原树存活期间借用节点。保留自有字节位置，避免跨解释器或不同运行库传裸指针。直接使用普通匹配器会多出一条被抑制的记录，实验使用 `CombinedScan` 复核。
- 上述两组分别测结构和数据流内核。后续应以同一匹配语义、相同证据、相同未决项和同一计时边界做联合对照。不能相加推算全仓速度。

## 验证

[三平台记录](results/scaling/verification32.json)含每台 2,565 项无跳过的引擎测试，两个 Linux 环境和 Windows 使用相同源树。[320 份对照](results/scaling/equivalent32.json)按此前协议核对，既有位置及判定没有变化。沿用[上一版矩阵](results/batches/overview.csv)。本轮没有新的 CWE 判定或独立语料误报测量。

在仓库根目录，安装项目依赖后可以离线回算。不会运行供测样例，也不需要下载语料、安装 Rust 或启动扫描器。

```sh
python -B -m unittest discover -s tests -p test_scaling_release.py
python -B -m evaluation.quality.scaling
```
