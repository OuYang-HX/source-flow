# 同一条调度上的三个位置

用 `interleavings` 的可选 `windowStart` 询问第二条序列的 `peer` 能否出现在第一条序列两个事件之间。第一条的终点仍由查询选区指定，起点使用从零开始的下标。`windowStart` 必须小于终点下标。同一对事件可以来自两个文件。

```python
from jstring import Inspector, Request

path = "Studio.py"
source = b"def west():\n    observe()\n    draw()\n\ndef east():\n    repaint()\n"
def step(mark):
    a = source.index(mark)
    return dict(start=a, end=a+len(mark), action=0)

a, b, p = (step(mark) for mark in (b"observe()", b"draw()", b"repaint()"))
spec = dict(lanes=[[a,b],[p]], initial=[], windowStart=0,
            peer=dict(file=path, start=p["start"], end=p["end"]))
request = Request(path, b["start"], b["end"], "interleavings", spec)
reply = Inspector({path:source}).decide(request).to_dict()
if reply["reason"] == "solved":
    window = reply["answer"]["facts"]["interleavings"]["window"]
    print(window["regions"])  # before, inside, after
```

若将第一条的动作改成 `1, -1`，第二条改成 `1, -1` 并补一条普通调用作为归还，令初始令牌为 `[0]`，对方可以先拿也可以后拿，不能在第一条持有期间拿到。只看两次比较会误以为存在这样的中间位置。

沿用[原模型](interleavings.md)的每线至多 12 步、4 个令牌和至多 338 个顺序状态。按共同前缀的事件进度合并后，每对进度至多保留三个区域代表，最多 507 条前缀。到达极大调度时，终点和对方没有全部访问的情况单列为 `unobserved`。每类提供一条能独立回放的执行顺序。没有选择该问题时，不额外保存这些前缀。

## [约定与分母](windows_plan.md)

[位置选择](results/windows/positions.yml) 在 80 份去重输入中命中全部 270 个调用位置。原两条绘画序列的 40 个手工问题和 818 个穷举问题合计 858 项。另有 140 个控制，全部拒绝。已按独立枚举验证全部 1,843 条区域证据和原先的状态、转移、等待与终点。10 种语法均有正负两向及拒绝控制，SQL 不在这个模型中。登记的 367 只指明确给定观察、重绘与使用动作的假设练习。

| 模型 | TP | FP | FN | TN |
| --- | ---: | ---: | ---: | ---: |
| 分别可在起点后及终点前 | 447 | 18 | 0 | 393 |
| 同一调度内存在中间位置 | 447 | 0 | 0 | 411 |
| 另保留可能未共同到达者 | 447 | 313 | 0 | 98 |

18 个边际误判都来自穷举题。419 题至少有一种未共同到达的调度，其中 106 题在别的调度里也能共同到达并居中。最保守口径在校准中多留 10 个负例，穷举中多留 303 个负例。[附加记录](results/windows/layer.json) 采用该口径，不把未共同到达解释为运行时无问题。旧序列模板存在关联，本次没有测实际并发系统。

Linux 单次定位 77.41 ms，按文件组合批量解析及求解 262.61 ms，独立枚举与评分另计。复算用 `python -m evaluation.quality.windows_study`。重采增加 `--capture <新目录>`。
