# 首个终止标记与显式计数

`sequence_boundary` 用读取时的序列状态比较两种边界。`terminated` 检查指定窗口是否缺少标记，`counted` 还要求首个标记距离窗口起点的偏移，等于指定格里的数值。

```python
from jstring import Inspector, Request

text = """def draw():
    a = [2,5,8,0]
    b = a
    b[2] = 0
    return a[0]
"""
start = text.encode().rindex(b"a[0]")
policy = dict(model="counted", marker=0, start=1, countIndex=0)
q = Request("strip.py",start,start+4,"sequence_boundary",policy)
f = Inspector({"strip.py":text}).decide(q).answer["facts"]["sequence_boundary"]
assert (f["initialFirst"],f["first"],f["declared"],f["relation"]) == (2,1,2,"early")
```

上例通过别名改写了第 2 格。现在第一个 0 提前一格，后面的 0 还在，按标记总数或只检查最后一格会丢掉这个信息。

- `start` 和 `countIndex` 都从序列第 0 个元素计数。`extent` 可选，默认到末尾。只检查左闭右开窗口内的标记。`offsets` 是相对窗口起点的位置，首个偏移可以是 0，找不到时为 `null`。
- `aligned` 表示满足约定。`early`、`late` 和 `missing` 表示提前、延后或缺失，`comparison` 为 `present`。未知边界、动态下标、条件写入或未支持的别名保留未知。记录分配与写入位置，报告中不复制原数组。
- 选择普通函数末尾读取的完整下标表达式，或 SQL 字面量选择列表的 select 节点。使用[已有存储模型](palettes.md)，支持 1 至 64 个 0 至 32767 的整数、局部别名和支持的值复制。SQL 只提供当前投影。空窗口与超出已知序列的请求无有效证据。
- `source-flow capabilities --fact sequence_boundary` 可查询示例。PR 的整点命中使用 `--match --facts sequence_boundary --queue sequence-boundary`。只有同一契约下可复核的完整负例才会延后。

## [预登记](sequence_boundary_plan.md) · [原始证据](results/sequence_boundary/)

40 个教学序列扩展为 440 个语法实例。两端各 176 个不满足、176 个满足均符合手标，88 个保护例保持未知。定位共 920 个位置，另外 480 个无标签位置保留，最后 744 个留下。仅为 C、C++ 登记显式约定下的标记与计数事实。该判断不证明真实字符串内存布局或外部调用行为。
