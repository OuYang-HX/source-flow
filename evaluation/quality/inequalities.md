# 多实参联合不等式

已有 ast-grep 调用定位时，可以选择整个调用，给 `argument_relation` 传入 `linear` 模型。下例要求点在给定半开区间内。两个距离始终为 1 和 0，分开取上下界会分别得到 −2 和 −3。

```python
from jstring import Inspector, Request

call = "draw(x + 1, x, x + 2)"
source = "def paint(x):\n    " + call + "\n"
offset = source.encode().index(call.encode())
contract = dict(model="linear", minParameter=1, maxParameter=4,
                forms=[[1, -1, 0, 0], [-1, 0, 1, -1]])
req = Request("page.py", offset, offset+len(call.encode()), "argument_relation", contract)
answer = Inspector({"page.py": source}).decide(req).to_dict()
result = answer["answer"]["facts"]["argument_relation"]
assert result["comparison"] == "absent"
assert result["numeric"]["margins"] == [1, 0]
```

每行最后一项为常数，前面是各实参的权重。所有行都要求加权和加常数 ≥ 0。仅检查明确写出的条件，允许负坐标。每个开放整数形参独立取给定闭区间。同一形参的不同引用共享一个值，来自不同调用的参数组合分别求解。每一行可以在不同输入处取到最小值。只要存在一行可以小于零，`comparison` 就是 `present`。

同一次调用的所有行复用参数的符号表达式。保留[原有模型](joint.md)的入口。最多 8 个参数、8 行、64 个调用组合和 8,192 个投影工作单位。参数范围、源表达式中间值、权重及常数在 −32,767 到 32,767 之间。最后的加权比较使用数学整数。只处理仿射表达式，非线性、除法、复杂写入和超预算留待复核。不推断路径可行性或目标语言的溢出行为。`review --match --facts argument_relation --queue argument-relation` 接受相同 JSON 契约，默认隐藏数值，仅标出未满足的条件序号。

## 受控比较

[封存说明](inequalities_plan.md)给出角色和评分方法。[定位规则](results/inequalities/positions.yml)、[Linux 记录](results/inequalities/checks.json)、[Windows 记录](results/inequalities/windows.json)和[评分代码](inequalities_study.py)可核对。80 道题各渲染十种语言。普通题每组 160 正和 160 负，另有 80 个范围外样例。留出题还有 400 个未分配角色的帮助函数调用。

| 方法 | 校准误报 | 留出误报 | 漏报 | 全部 1,200 命中中仍待审 |
| --- | ---: | ---: | ---: | ---: |
| 仅定位 | 160 | 160 | 0 | 1,200 |
| 每个参数独立取界 | 100 | 140 | 0 | 1,120 |
| 保留输入关联 | 0 | 0 | 0 | 880 |

所有 160 个范围外问题均未求解、全部保留。400 个未分配角色的调用也保留，不计入误报和漏报。独立取界用同一次答卷中各实参的区间重算，未另跑一份旧程序。共有 24 张题卡的结果受关联影响，十种语言合计 240 条。只有目录明确点名的 17 个语言与编号组合关联到条件事实，其他语言仅证明相同算术问题可表达。这里没有验证实际程序的弱点识别率。

两台设备的原始答卷、登记信息、评分摘要一致。单次分项计时如下，单位毫秒。定位包含临时文件和扫描进程准备。求解包含逐题建立视图。上下文单独计时。所有数字只描述这次实验。

| 平台 | 定位 | 800 次求解 | 原始上下文 | 带队列上下文 |
| --- | ---: | ---: | ---: | ---: |
| Linux | 144.64 | 616.37 | 27.95 | 51.38 |
| Windows | 5,407.75 | 1,133.82 | 42.21 | 84.31 |

另一次只计定位的复测核对了所有文件的命中范围。Windows 的版本检查、准备文件、装载语法准备、扫描进程、清理和结果解码依次用时 17.62、465.67、136.19、1,208.77、182.49、13.51 ms，合计约 2.02 秒。Linux 对应为 2.46、34.19、38.72、45.85、8.13、14.46 ms。前后波动明显，不能以第二次分项解释首次全部耗时。日常 PR 接入直接读取已有记录，可省去课堂题临时写盘及重复定位。另见[接入说明](../../docs/pr-guide.zh.md)。

离线复核用 `python -m evaluation.quality.inequalities_study`。需要重新定位和求解时可用 `--capture 新目录`。
