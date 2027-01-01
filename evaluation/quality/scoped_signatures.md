# 同名接收者的可见范围与重复检视

当 Java 方法里有 catch、资源声明、循环或者 switch 时，区分一个名字是否有确定的声明和它的运行值是否固定。前者可以通过局部声明的可见范围回答。`snapshot-results` 遇到这些结构时按名字和具体使用位置查找。资源不泄漏到 catch、finally，增强循环变量不覆盖迭代表达式。遇到不明确的同名模式、跨标签局部声明或多个匹配时保留未知。仍按[快照声明共识](signatures.md)拒绝推断缺失库的方法。

## 避免每组记录重复解析公共文件

```python
from jstring.review import PreparedBase, review

def review_groups(library, batches):
    prepared = PreparedBase(library, records_only=True)
    for sources, records in batches:
        yield review(None, sources, records, whole_match=True,
                     facts="routine_profile", contract={"group":"snapshot-results"},
                     prepared_head=prepared)
```

所有源码为文件名到 UTF-8 字节的映射。每个 `sources` 必须显式给出本次所需的辅助文件，缺失的文件不会从之前的版本或模板添加。准备对象仅保留有界的语法和可选单元目录，供同一进程顺序使用。所有语言共用这条路径，每个新快照重新做语言推断和语义分析。支持把 `prepared_head` 和要求基线完全一致的 `prepared_base` 一起传给 `review`。两边同时可用时，保持基线中未改文件的语法树身份，再补入新模板中路径、语言和字节都相同的文件。不同解析设置会回退。准备对象的上限仍为 512 文件、4 MiB 源码和路径，`records_only=True` 跳过单元清单。

## [原问题与计量口径](scoped_signatures_plan.md)

[上次](signatures.md)原位置和模式全保留。单文件的 5,305 条调用仍全未知。加 10 个公开教学支持文件后，原 1,835 条 void 结论全部保留，另有 1,575 条从未知变为 void。共 3,410 条可判、1,895 条未知。原先 705 个待审方法降到 523 个，其中 460 个含未知，63 个没有独立调用。手写声明题的 23 个有值、20 个 void 和 10 个未知均不变。

原 252 组 47 个有标签方法的 341 处调用中 128 处确认 void，其余 213 处未知。每个都有未决调用，因此保守待审仍是 17 正、30 负，校准 5 正 9 负、留出 12 正 21 负。只看有值证据会漏掉 17 个正例。另有 36 个无标方法，仍保留 2 个。队列的总体变化不能换算成该问题的误报改善。

| 单次成对测量 | 基本检视 | 语法准备 | 复用检视 | 含准备耗时变化 |
| --- | ---: | ---: | ---: | ---: |
| [Linux](results/scoped_signatures/reuse.json) | 1,536.34 ms | 1.31 ms | 1,085.17 ms | −29.3% |
| [Windows](results/scoped_signatures/windows-reuse.json) | 3,343.83 ms | 2.45 ms | 2,270.27 ms | −32.0% |

两端分别完成 395 对检视，完整报告、队列及计数逐字节相同。两端采集的引擎、原始结果和报告摘要一致。新作用域分析也有成本。独立冷采集在 Linux 从上一轮 1,300.16 ms 变为 1,528.88 ms，不能把语法复用的收益当成单次检视加速。未做多次统计或外推到其他工作负载。

`python -m evaluation.quality.scoped_signatures` 重算本轮归档。加 `--archive <原归档> --capture <新目录>` 重新采集。两端原始记录摘要相同，仓库只保留一份和两组平台摘要。

## 0.138 同一语法快照内的声明索引

独立调用的返回问题只查声明，无需再建立整套值和写入索引。按需共享成功的只读类成员表和方法签名，上限分别为 256 和 2,048 项。每次复用仍扣除原先相同的查询预算，失败或未填完的表不进入缓存。更新任一文件后不沿用这些语义信息。

同一 Linux 机器再跑原方案，[两种输入的计分和逐项摘要](results/scoped_signatures/shared-checks.json) 完全相同，[完整报告的摘要](results/scoped_signatures/shared-reuse.json) 也相同。本轮基本检视 1,347.91 ms，准备 1.22 ms，复用检视 875.75 ms。另一次带支持库冷采集从 1,528.88 降至 1,315.60 ms，仍略高于 0.136 的 1,300.16 ms。各轮都只有一次采集，不能据此断言有稳定的百分比收益。
