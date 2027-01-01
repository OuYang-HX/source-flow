# 从调用点回推必要的动作状态

`event_requirement` 回答一个具体问题。当前函数从约定的初态出发，有没有某种布尔输入，能在到达选中的调用时仍处于不允许的状态？调用方用简单名称指定动作和观察点。分析只读取源码，不运行项目。

```python
from jstring import Inspector, Request

source = b"""def draw(x: bool, y: bool):
    ink()
    if x:
        stamp(y)
    if not x:
        stamp(not y)
    show()
"""
contract = dict(target="show", initial=0, allowed=[2],
                events={"ink":[1,1,1], "stamp":[[0,0,0],[0,2,2]]})
offset = source.index(b"show()")
request = Request("Studio.py",offset,offset+6,"event_requirement",contract)
decision = Inspector({"Studio.py":source}).decide(request)
fact = decision.answer["facts"]["event_requirement"]
assert fact["comparison"] == "present"
assert fact["violations"] == [1,2]
```

动作 `ink` 总把画布置于状态 1。`stamp` 的两行分别对应参数假、真。参数为假时回到 0，为真时可把 1 变到 2。选中 `show()` 前的状态应为 2。四行依次为 00、01、10、11，行号从 0 起。01 和 10 违反约定。使用 `review` 时传入相同契约，选择整个调用表达式，`--queue event-requirement` 输出仍需核对的条目。摘要中的 `example` 给出一行输入的序号与沿途动作行号。默认保留定位作用域，不展开动作名或参数源码。

## 为什么从目标往回走

1. 对当前函数构建[局部布尔值](local_flags.md)的控制流掩码。在快照内缓存最多 32 个编译结果，同一函数中的多个观察点可共用。不同契约不会共用最终答案。
2. 取能到达所选调用的输入行。对每个不允许的状态，把这些行记为可能违反。其余状态初始化为空集。
3. 逆序经过每个动作，只处理同时到达动作和观察点的行。若某一行执行了动作，则用该行实参选定的转移表查下一状态的违反集合。没有执行的行维持原值。最后读取初态的集合。
4. 队列对否定答案另按输入行正向重放匿名转移表，检查输入划分、位置、顺序、参数分组与最终状态。缺失、矛盾、超限和未知均留审。检查适用于工具自己的内部报告。

这一步的倒查工作量与动作数和状态数的乘积成正比，输入至多 64 行，掩码能放在一个 64 位整数中。无环控制流、至多 16 个动作名、8 个状态、64 个调用位置。只承认未遮蔽的无接收者独立调用，目标必须无参数。其他同名观察调用须无副作用。动作只执行约定的转移，不改写局部变量，正常返回。允许声明的动作参数是一个纯布尔表达式。JavaScript 需明确传 `booleanInputs=true`。所有行都绕开观察点时，`reached` 为空，`excluded` 保留完整输入域。缺少动作模型时不会根据名称猜测效果。

## 固定回归

[原方案](event_requirement_plan.md)在 `8e1dbc5` 冻结。108 个场景 × 10 种语法，共 1,080 个标注调用。复用[原调用定位器](results/event_requirement/positions.yml)。四行手标经独立顺序枚举核对。常规题验证所有可达行、违反行和最终状态。两组各 360 个常规判断一致，180 个保护题留审。保护题不计入下表的 TP、FP、TN、FN。

| 检视范围 | 留审 | TP | FP | TN | FN |
| --- | ---: | ---: | ---: | ---: | ---: |
| 标注点只看定位 | 1080 | 360 | 360 | 0 | 0 |
| 标注点加状态判断 | 720 | 360 | 0 | 360 | 0 |

全量定位有 4,150 个调用，其中 3,070 个未标注，一律保留后共 3,790 个留审。Linux 单轮定位 200.7 ms，标注点检视 537.8 ms，普通摘要 33.3 ms，带队列摘要 65.5 ms。此轮未分析其他 3,070 个调用。运行 `python -m evaluation.quality.event_requirement_study` 可离线重放。[90 个条件事实](results/event_requirement/layer.json)代表九种显式抽象协议，不能据此推断真实项目的误报率、漏报率或自动识别业务角色的能力。
