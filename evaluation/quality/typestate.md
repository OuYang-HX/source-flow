# 0.117 · 每个对象一张状态表

[流程标注](studio_steps_cases.py) · [表示标注](pigment_types_cases.py) · [评分与回放](typestate_study.py) · [计时和校验](results/typestate/checks.json) · [直线句柄分析](handle.md)

用 `handle_state` 提问时，可以指定某个对象在当前阶段能否被使用。状态随对象走，赋值、实参传递和返回值可以指向同一对象。该思路参考 [Strom 与 Yemini 关于 typestate 的论文](https://web4.ensiie.fr/~guillaume.burel/download/strom86typestate.pdf)。这里只检查调用方提供的有限状态表，声明的操作语义需要单独核实。

```python
from jstring import Inspector, Request

src = """def issue(n): return n
def retire(n): pass
def color(n): pass
def approve(n): pass
def amend(n): pass
def paint():
    x = issue(1)
    y = x
    approve(y)
    amend(x)
    color(x)
"""
start = src.encode().rindex(b"color(x)")
options = dict(model="typestate", acquire="issue", use="color", release="retire",
               allowed=2, transitions={"approve": [1, 1], "amend": [0, 0]})
request = Request("art.py", start, start + len(b"color(x)"), "handle_state", options)
answer = Inspector({"art.py": src}).decide(request).to_dict()
```

每次 `issue` 返回新的抽象身份，起始状态 0。可选的第二个获取标记 `otherAcquire` 从 1 开始。`transitions` 每行按当前状态编号给出后继状态，所有行等长，操作数和状态数均为 1 至 8。第二种获取方式至少需要两个状态。`allowed` 的第 i 位表示允许在状态 i 使用。例中批准将状态改为 1，修改又改回 0，只有状态 1 允许使用。因此 `selectedState` 为 0，`comparison` 为 `present`，交给审阅者。

结果中 `operation` 是按标记名称排序后的行号，`history` 按发生顺序列出目标对象的事件下标与新状态。报告保留源码位置和编号。`review --match --facts handle_state --contract '…' --format context --queue handle-state` 会从证据重放状态转换，只暂缓有完整证据的允许项。前提包括单文件内的直接调用、按值复制身份、无外部别名和隐式释放。分支、已释放对象上的操作和无法解析的调用保留复核。最多 32 个身份、96 个事件、256 个证据位置和 8192 个工作单位，超限保留。

## 测量范围

两组手工标注共 72 张卡片，分别渲染到 10 种语法。两份分组中每个模型各有 20 条不允许、20 条允许、20 条必须保留的样例。6 个模型的 480 个常规答案和状态路径符合标注，240 个保护项均保留。已标注的队列从 720 降至 480。通用规则还命中 2,370 个未标注位置，这一比例不可外推到所有命中。

| 练习 | 条件对应的 CWE | 声明的判断依据 |
| --- | --- | --- |
| gate | 408 | 修改后是否仍有批准 |
| stages | 841 | 阶段是否按序完成 |
| spec | 573 | 是否按声明的调用协议使用 |
| kind | 843 | 标记的表示种类是否符合预期 |
| convert | 704 | 转换后是否为指定表示 |
| variant | 351 | 读取的分支是否匹配当前种类 |

这些只提供显式契约下的条件事实。没有从任意接口推导规范、验证真实布局或发现实际缺陷。各语法共享手标配方，不能视为独立统计样本。
