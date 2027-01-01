# 对象副本、派生视图与版本

一个变量复制另一变量时，两者指向同一身份。若按约定裁出局部视图，视图有自己的身份、来源和创建时的版本。更新原画时只递增原画的版本号。以后读取视图时检查这两个版本是否仍一致。不同原画即便请求参数一样，也有独立的历史。

```python
from jstring import Inspector, Request

data = b"""def issue(n): return n
def crop(p): return p
def refresh(p): pass
def color(p): pass
def retire(p): pass
def paint(turn):
    root = issue(2)
    alias = root
    part = crop(alias)
    x = crop(part)
    if turn == 0:
        refresh(alias)
    color(x)
"""
start = data.rindex(b"color(x)")
policy = dict(model="views", check="expired-view", acquire="issue", release="retire",
              use="color", derive="crop", refresh="refresh", branches="zero-tests")
request = Request("canvas.py",start,start+8,"handle_state",policy)
facts = Inspector({"canvas.py":data}).decide(request).answer["facts"]["handle_state"]
assert facts["disallowed"] == [0]
assert facts["paths"][0]["viewPath"] == [0,1,2]
```

这里只读取绘图片段。标记声明是占位符，语义由契约指定。`viewPath` 按原画、一级视图、二级视图的顺序解释所选身份。版本和所有权描述观察操作发生前的状态。`handles` 记载各身份上直接发生的标记和局部改绑，不能代替对原画的判定。常规报告保存完整事件，`--queue handle-state` 仅在可重放的所有路径都没有指定情形时暂缓。可省去 `branches` 限为直线代码。

## 观察问题与条件依据

| check | 其他标记 | 需要复核的条件 | 计入的语法 |
|---|---|---|---|
| owner-ended | 无 | 使用时所属原画已经退回。[416](https://cwe.mitre.org/data/definitions/416.html) | C、C++ |
| expired-view | refresh | 使用视图时原画仍在，但已经更新。[825](https://cwe.mitre.org/data/definitions/825.html) | C、C++ |
| release-view | 无 | 将严格位于内部的视图当成原画退回。[761](https://cwe.mitre.org/data/definitions/761.html) | C |
| release-borrowed | otherAcquire | 退回的是借入的原画，假定借入对象不属于可退回的分配域。[590](https://cwe.mitre.org/data/definitions/590.html) | C |
| release-invalid | otherAcquire | 退回的是借入对象、局部视图或已退回的对象。[763](https://cwe.mitre.org/data/definitions/763.html) | C、C++ |
| release-marked | clear | 退回的原画仍有未清除的写入。使用任意视图会给原画着色，只能在原画上整体擦除。[244](https://cwe.mitre.org/data/definitions/244.html) | C、C++ |

对应的是上述条件关系。没有推断真实分配方式、地址、指针偏移、内存擦除效果或外部库行为。对这些条件以外的情况不给出安全结论。十种过程语法都测试抽象身份关系，矩阵仅增加目录明确列出的十个条件练习格子。SQL 不适用该过程模型。

## 范围和成本

入口函数可将已绑定的身份传给一次派生操作并绑定其结果。支持嵌套视图、按值复制、同文件辅助操作和条件改绑。刷新时不遍历已有视图。最后沿父关系回溯所选对象，至多 32 个身份、96 个事件、256 个位置。0.164 对辅助函数内部新建视图保留未知，[0.165 起支持受限的辅助创建](view_helpers.md)。无法核实的归属、在观察前操作过期视图、先前不合法的退回、预算不足均保留未知。[分支和路径上限](branch_inventory.md)保持不变。

在 `d771a5c6` 冻结[两个](view_life_cards.py)[题组](view_owner_cards.py)和[评分](view_frames_study.py)。按行手标，独立回放时用集合标记每次更新时已有的视图，核对整个来源链和四行结果。每种题校准与留出各六个配方，各渲染成十种语法。原定位队列保留全部命中，需复核为正类。

| 分区 | 常规 | 原 TP / FP / FN / TN | 新 TP / FP / FN / TN | 守护留审 |
|---|---:|---|---|---:|
| 校准 | 240 | 120 / 120 / 0 / 0 | 120 / 0 / 0 / 120 | 120 / 120 |
| 留出 | 240 | 120 / 120 / 0 / 0 | 120 / 0 / 0 / 120 | 120 / 120 |

720 个标注位置全部命中，480 个常规位置答对。标注队列 720 → 480。另有 2,660 个未标注调用，全部保留时总队列为 3,380 → 3,140。非空标注简报 629,000 → 447,010 字节。Linux 单轮定位 178.5 ms、标注审查 698.5 ms、队列简报 64.8 ms。可用 `python -m evaluation.quality.view_frames_study` 离线核对[原始记录](results/view_frames/)。
