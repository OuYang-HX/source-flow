# 跨函数检查动作前置条件

在 [`event_requirement`](event_requirement.md) 的契约里加入 `"helpers":"direct"`。观察点放在调用方，可以把动作交给同一源码文件的直接辅助函数。以绘画课为例，先上色，再根据条件盖章，展示时必须盖好章。

```python
from jstring import Inspector, Request

code = b"""def prepare(a: bool, b: bool):
    if a: return
    ink()
    stamp(b)
def draw(x: bool, y: bool):
    prepare(x,y)
    show()
"""
at = code.rindex(b"show()")
policy = dict(target="show", initial=0, allowed=[2], helpers="direct",
              events={"ink":[1,1,1], "stamp":[[0,0,0],[0,2,2]]})
q = Request("drawing.py", at, at+6, "event_requirement", policy)
f = Inspector({"drawing.py":code}).decide(q).answer["facts"]["event_requirement"]
assert f["violations"] == [0,2,3]
```

按声明顺序排列布尔输入，最后一位变化最快。第 1 行表示 `x=False, y=True`，这一行完成上色和盖章。第 2、3 行中辅助函数提前返回，调用方仍会执行 `show()`。

## 如何复核

1. 从选定观察点提取能到达它的输入行。每个函数先把局部赋值、动作和分支归纳为输入位集，分析快照内缓存至多 32 份。缓存不含动作表或某次调用的实参。
2. 把实参按声明顺序组合为子函数的输入编号，按实际调用分别映射回外层行。同一函数复用语法和位集。只处理能到达观察点的行。叶动作按逆序传播状态要求。
3. `frames` 记录调用点、声明、父调用编号和输入映射，`-1` 表示该行未参加这次调用。各动作记录局部和入口处生效的行。过滤前，队列单独检查调用链、分支映射和源码次序，并从初始状态逐行正向重放。可以配合[辅助动作队列](event_roles.md)验证动作，普通函数调用本身仍保留。

只支持稳定的单文件过程集合、唯一普通声明、按值传递的 0–6 个布尔形参和独立的无返回值辅助调用。Java 辅助方法须为静态，C 与 C++ 要求定义先于调用，JavaScript 带参函数需要 `booleanInputs=true`。动作和观察名称由调用方提供，与本地函数分开。以正常返回为前提，入口至多 64 行布尔组合。最多深入 4 层、16 个辅助声明、32 次调用和 64 个生效动作。还受已有的文件、语法和工作预算约束。无法唯一绑定、动态行为、未知副作用、可达递归或超限时保留。

## [两组等价改写](event_helpers_plan.md)的结果

每组 1,080 个检查点。初始模式在 720 个常规点上均未知，720 个都送审。开启辅助调用后，720 个与预期完全一致。常规送审误报 360 → 0，漏报 0 → 0。360 个保护题全部保留，总队列 1,080 → 720。Linux 和 Windows 的逐题编码相同。没有增加独立场景或 CWE 计数。

| 1,080 个位置，求解和队列合计 | Linux 原模式 | Linux 启用 | Windows 原模式 | Windows 启用 |
| --- | ---: | ---: | ---: | ---: |
| 单层转交 | 539 ms | 919 ms | 1,044 ms | 1,985 ms |
| 两层、条件和提前返回 | 515 ms | 1,305 ms | 1,094 ms | 2,740 ms |

每个位置新建一份审阅，单轮测量包含语法解析。原模式遇到未知调用会提前停止。计时不含外部定位，不代表真实 PR 的端到端延迟。可运行 `python -m evaluation.quality.event_helpers_study` 核对[四份逐题结果](results/event_helpers)。
