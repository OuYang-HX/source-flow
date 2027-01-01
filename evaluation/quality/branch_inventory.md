# 分支中的对象身份、归还与峰值

`handle_state` 原有的七种[身份](handle.md)和[归还](disposition.md)问题，均可加 `"branches":"zero-tests"`。与[逐对象状态表](split_handles.md)共用条件分区。适用于 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、C、C++、Rust 的绘图标记。SQL 不使用这个过程模型。

```python
from jstring import Inspector, Request

data = b"""def issue(n): return n
def color(n): pass
def retire(n): pass
def paint(turn):
    x = issue(5)
    y = x
    if turn == 0:
        retire(y)
    if turn != 0:
        y = issue(3)
    color(x)
"""
pos = data.rindex(b"color(x)")
policy = dict(model="released-use", acquire="issue", release="retire",
              use="color", branches="zero-tests")
q = Request("pad.py", pos, pos+8, "handle_state", policy)
f = Inspector({"pad.py":data}).decide(q).answer["facts"]["handle_state"]
assert f["disallowed"] == [0]
```

查询只读绘图源码。第一行输入的 `turn` 为零，`y` 与 `x` 最初是同一张票，退回 `y` 会同时改变 `x` 的状态。第二行只是让 `y` 改绑到新票。每个输入在两次判断中保持相同。并列各个分支的所有可能值会混入无法到达的组合。

## 提问范围

| 模型 | 观察位置和含义 |
| --- | --- |
| released-use | 使用前，这个身份已经退回 |
| lost-reference | 到观察点为止，曾经覆盖最后一份仍有效的引用 |
| outstanding-end | 末句作为正常出口标记，仍有未退回的身份 |
| peak-cost | 到观察点为止，同时占用的历史峰值严格超过给定上限 |
| double-release | 在所选退回操作之前，同一身份已经退回 |
| wrong-family | 首次退回所用操作与领取类别不匹配 |
| uncleared-release | 首次退回前仍有未擦除的写入 |

输入为最多四个固定数值形参，条件限单个形参与零相等或不等。最内层分支沿用已存在的变量。只在两个方向都可达时复制对象绑定和已发生的事件。不同分支可以领取编号相同、用量不同的新票，账目随分支独立。各路径共享辅助函数摘要与总工作上限。最多八层条件、每条路径十六次测试、合计 768 条事件和 1,536 个位置。模型假设标记声明稳定、操作正常返回、只按值复制、没有隐式回收。打断流程、间接调用、到达任何一个不支持的分支或超限时保留整项。

选 `--queue handle-state` 后，仅当输入行完整、每条路径的判断和事件都可回放且均为否时暂缓。默认报告会在每个分支内隐藏实际用量和上限。需要原值时使用 `Inspector.decide` 或完整报告的 `--include-values`。

## 固定分母

[两组](branch_token_cards.py)[手标](branch_studio_cards.py)与[取数和评分](branch_inventory_study.py)在 `6da27ac8` 冻结。84 张配方生成 840 个观察点。独立重数绘图动作核对手标。沿用同一批定位结果和同一版分析器，交替运行原直线模式及新增选项。每个常规位置检查全部四行、分支路径与对应事件，合计 2,240 行。需复核为正类。

| 分区 | 常规 | 原 TP / FP / FN / TN | 新 TP / FP / FN / TN | 原 → 新常规未知 | 保护留审 |
| --- | ---: | --- | --- | --- | ---: |
| 校准 | 280 | 140 / 140 / 0 / 0 | 140 / 0 / 0 / 140 | 280 → 0 | 140 / 140 |
| 留出 | 280 | 140 / 140 / 0 / 0 | 140 / 0 / 0 / 140 | 280 → 0 | 140 / 140 |

标注队列 840 → 560。定位共命中 3,520 次，包含 2,680 个未单独标注的位置。若将这些位置全部保留，队列为 3,520 → 3,240，减少 8.0%。这一步只分析标注的 840 个位置，没有对其余调用推算正确率。本组沿用既有问题，不扩大 CWE 数量。

Linux 单批定位 206.9 ms，840 个观察点审查 489.6 → 620.2 ms，队列简报 53.1 → 66.2 ms。非空页 616,140 → 499,110 字节。新模式多做分支验证，时间增加约 26.7%。用 `python -m evaluation.quality.branch_inventory_study` 离线核对[记录](results/branch_inventory/)。
