# 0.36 · 一次进入函数，多个调用位置

只看调用点数量会把互斥分支重复相加，也会漏掉同一位置的多次访问。`call_totals` 接收一个完整函数和选定的直接调用集合，按相同的入口条件求这些位置的访问总数。它不负责从名字认定调用的业务含义。

```python
from jstring import Inspector
import re

file = "Palette.java"
src = b"""class Palette {
    void dot() {}
    void paint(boolean warm) {
        if (warm) dot();
        if (!warm) dot();
    }
}
"""
first = src.index(b"void paint")
last = src.index(b"}", first) + 1
sites = [dict(start=m.start(), end=m.end())
         for m in re.finditer(rb"dot\(\)", src) if first <= m.start() < last]
view = Inspector({file: src})
row = view.assess(file, first, last, fact="call_totals",
                  contract={"sites": sites, "maximum": 1})
fact = row["facts"]["call_totals"]
print(fact["minCount"], fact["maxCount"], fact["comparison"])
```

结果为 `1 1 within-limit`。两个出现位置各自取值 0 到 1，两者直接相加会得到 0 到 2。沿同一个布尔参数求值时，只有一条分支能执行。这里按字节定位仅便于展示，真实接入应从已有的语法匹配中选择节点。同一份文件的选区都按 UTF-8 半开字节范围给出，避免复用上一版源码的坐标。

## 能力和前提

* `sites` 接受同一函数中的 1 至 16 个不同直接调用表达式，排除语句分号。`maximum` 是非负整数或至多 78 位的规范十进制字符串。`minCount` 与 `maxCount` 是十进制字符串。上界不超过阈值为 `within-limit`，下界超过为 `over-limit`，横跨阈值为 `crosses-limit`。未知结果不给出上下界。旧 `assess` 对错误的契约结构仍抛出 `ValueError`。
* 区分正常返回、提前退出和下一条语句。Java 与 Python 共用[单点循环计划](../../jstring/invocations.py)，在计数器比较发生变化的位置切分，重复区间用乘法处理。Python 仅限孤立普通函数。单独回车可能改变注释终点，特殊编码可能改变词法切分，两项计数查询均保守处理。
* JavaScript、TypeScript、TSX、ArkTS、Go、C、C++、Rust 的[附加路径](../../jstring/portable_totals.py)用最多 16 位表示四个不变布尔量的赋值。支持简单分支、条件取反、合取、析取、直接调用和裸返回。验证未执行尾部，遇到未建模的循环、参数改写、宏等保留未决。SQL 存储过程不在本实现内。
* 假定源程序有效、回调绑定稳定且正常返回、没有写入、重入或其他影响计数的效果。Python 另需普通布尔量与标准内建 `range`。选择集是否完整由调用者给定。选中函数至多 2,048 个语法节点和 64 KiB，证据最多 64 条，工作预算有限。次数与后端操作、网络请求和资源耗时的关系需另行验证。任何无条件送审均保留全部候选。

## 首次结果

[实现与协议](call_totals_plan.md)于打开[独立组](call_panel/evaluation/quality/call_budget_panel.md)前封存，保留[原清单](call_panel/evaluation/quality/results/call_budget_panel/SHA256SUMS)与[逐题答复](results/totals/joint.jsonl)。未编译、运行或导入教学片段。208 个完整函数和 1,570 个指定点全部精确定位。两种角色共享部分结构模板，不能当作独立随机样本。

| 课堂约定 | 有界题 | 精确区间、判定及调用位置 | 未决 | 应拒绝且已拒绝 |
|---|---:|---:|---:|---:|
| 每次通过管理器单独读取一张色卡 | 94 | 74 | 20 | 10 |
| 每次在服务端单独读取一块拼图 | 94 | 74 | 20 | 10 |
| 合计 | 188 | 148 | 40 | 20 |

独立评分包含拒绝对照，合计 168/208。40 个有界未决来自 22 个 Python 标注形参和 18 个 C 标准头场景。另有 20 个无界对照全部返回未知。Python 和 C 组中的 4 个无界对照在检查签名或文件环境时已被拒绝，这部分没有证明循环分析能力。[原记录](results/totals/observations.json)保留全部原因。

问“是否存在一次入口赋值使总数超过限额”。188 个有界标签中 126 个为是，62 个为否。按相同标签比较以下处理，未知归入未判定列。

| 处理 | 真阳性 | 真阴性 | 假阳性 | 假阴性 | 正例未判定 | 负例未判定 |
|---|---:|---:|---:|---:|---:|---:|
| 语法出现次数直接与限额比较 | 122 | 22 | 40 | 4 | 0 | 0 |
| 联合求值 | 99 | 49 | 0 | 0 | 27 | 13 |

上述第一行是人为设定的朴素基线。ast-grep 只负责指出候选。第二行的 99 个判是分为 33 个必超和 66 个可能超。条件策略若仅排除已证实不超的 49 个，208 项还剩 159 项，其中 40 个有界未知、20 个无界未知仍要复核。不能宣称在实际 PR 上消除了误报或漏报。没有额外业务前提时队列维持 208 项。

另比较[逐点区间求和](results/totals/singles.jsonl)。Java 的 22 道有界题中逐点相加有 10 个精确区间、12 个过宽区间，有 4 个负例也会被当成可能超过。联合计算 22 个区间都精确。Python 的相同题型两者均拒答。

## 时间和跨平台核对

* Linux A 计时，[每次新建视图](call_costs.py)，两轮预热，交替 16 对。Java 24 题含 2 个无界对照。逐点相加与联合查询中位耗时分别为 18.668 和 3.546 ms，新建视图另计 0.973 和 0.851 ms。Python 24 题两侧都未给出完整答案，无法比较有效求解速度。
* [定位开销](call_locator_cost.py)另测 16 对。原方式 208 次启动，按语法分组后 10 次，包含临时目录、文件准备与 Tree-sitter 选择。两组中位数为 1,432.288 和 130.056 ms。逐对比值中位数 11.16，所有位置相同。这个收益只适用于逐个启动的基线。
* `state` PR 的 192 对中位耗时为 21.324 → 21.303 ms，P95 为 28.528 → 27.929 ms。`state,constraints` 从 141.628 到 142.053 ms，P95 为 173.372 → 177.328 ms。`reachability` 从 127.674 到 127.386 ms，P95 为 156.889 → 160.140 ms。两项尾部变慢。历史 323 份证据的评分与精确位置无变化。
* [0.35 两版视图均新建的补测](edit_scale.md)在 Linux B 用 40 个 Java 文件、每组 24 对。6 KiB 文件局部改 1、10、40 个，默认耗时除以开启增量解析耗时的中位数分别为 1.011、1.052、1.176。18 KiB 组为 1.011、1.073、1.235。宽改各组 0.995 至 1.005。计时包括两版视图和检视查询，解释器已加载，排除磁盘和规则定位。[样本](results/edit_scale/pairs.jsonl)包含预试。

[目录](results/totals/overview.csv)只把额外的入口条件和操作含义当作条件证据。按 [CWE-1073](https://cwe.mitre.org/data/definitions/1073.html) 的客户端场景及 [CWE-1060](https://cwe.mitre.org/data/definitions/1060.html) 的服务端场景，各有 8 种语法出现正反两类精确答案。C、Python 和 SQL 保留空缺。是否真正缺少批处理、是否有缓存、服务器实际执行次数和查询计划均无证据。957 个现行编号分成 6 个有公开场景评分、105 个有条件事实、79 个仅有语法练习、767 个待验证。10,527 个语言组合仍有 8,975 个空缺。

## 复核

在该版仓库根执行 `python -B -m unittest tests.test_totals_release`，可复算[评分](results/totals/score.json)、范围、分类、[时间](results/totals/benchmarks.json)和[校验记录](results/totals/verification36.json)。手动在 Windows 执行请加 `-X utf8`。清单完整性校验只统一相对路径分隔符。首次原脚本直接在 Windows 上因反斜杠差异拒绝了清单，保留原七个摘要，路径规范化后才继续。两台 Linux 与 Windows 复算得到相同的选择、原始回答和指标。

要重跑原始定位，依照[独立协议](call_panel/evaluation/quality/call_budget_panel.md)进入 `evaluation/quality/call_panel` 使用 Linux 工具。`PANEL_GRAMMARS` 指向仓内 `evaluation/cwe/grammars.py`。分组重跑在仓库根使用 `evaluation.quality.totals_study.capture(新目录的 Path 对象, ast-grep 可执行路径)` 并配置相同的受信任语法归档。不要将不受信任的脚本作为语法工具。
