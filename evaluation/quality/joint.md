# 0.94 · 在一次调用中核对多个实参

[手工余量和例题](joint_cases.md) · [调用定位](results/joint/calls.yml) · [评分方法](joint_study.py) · [取数与计时](results/joint/checks.json)

给 `argument_relation` 选择一个完整调用，显式给出每个开放整数形参的闭区间。约定每个调用实参的含义。对所有约定取值检查下表中的各项是否均非负，返回最小余量。存在负数为 `present`，全部非负为 `absent`。不清楚时为 `unknown`。

| model | 位置顺序 | 共同检查 | 附加余量 |
|---|---|---|---|
| index | 下标、元素个数 | 两项非负 | 元素个数 − 1 − 下标 |
| window | 起点、长度、总长 | 三项非负 | 总长 − 起点 − 长度 |
| storage | 数量、容量 | 两项非负 | 容量 − unit × 数量 − extra |

```python
from jstring import Inspector, Request

src = "def paint(x):\n    draw(x, 10-x, 10)\n"
expr = "draw(x, 10-x, 10)"
start = src.index(expr)
query = Request("grid.py", start, start+len(expr), "argument_relation",
                dict(model="window", minParameter=0, maxParameter=10))
f = Inspector({"grid.py": src}).decide(query).to_dict()["answer"]["facts"]["argument_relation"]
print(f["comparison"], f["numeric"]["minimumMargin"])  # absent 0
```

上例起点为 10 时长度恰好是 0。拆开取最大值会把两个 10 放在一起，误判超出 10 个单位。完整查询保留每个形参声明的系数，用相同的调用方组合替换所有列。每组中检查各个表达式的最小值及最终不等式，取全部组合的下界。无须遍历整数区间。

- 使用 [原有整数投影](linear.md) 的小整数模型。源码中的中间表达式限于 −32767 至 32767，比较时的余量使用数学整数。`unit` 为 1 至 32767，`extra` 为 0 至 32767。仅支持加减、正负号和一侧为常数的乘法。
- 十种过程语法共用按名称查直接调用者的来源图，支持同文件辅助返回和单次赋值。所有实参共享 64 组调用组合和 8192 单位投影预算。名义参数域、普通整数、无隐藏写入和完整的直接调用集合均由使用方保证。不证明分支可达性、外部可控性或运行时内存布局。
- 使用 `review --match --facts argument_relation`，配合 `--contract` 指定问题。在上下文输出加 `--queue argument-relation`，只暂缓具有完整位置、调用证据和逐项非负判断的否定结果。默认不输出具体数值，完整报告可用 `--include-values` 查看 `numeric`。

## 课堂观测

十种语法各自呈现 36 张手写题卡。定位器观察 690 个调用，360 个已标注完整调用均命中，330 个未标注。每组校准与留出各含 120 道普通题、60 道保护题。普通题的 240 个判断及最小余量与标签相同，120 个保护题全部未知且保留。送审从 360 条减至 240 条，普通题负例保留从 120 降至 0，正例均保留。

本组的负例刻意强调关联性。若独立取三个或两个实参的边界，全部 120 个负例都无法排除。对照来自相同来源图的边界计算。各语法翻译自同一组题，不能当作 360 个独立项目。Linux 单轮定位 96.5 ms，逐份 review 312.9 ms，生成完整页和筛选页分别为 13.4 和 50.6 ms。非空筛选页共 183,508 字节，普通页 243,047 字节。

目录仅登记明确约定下的下标范围、区间长度和所需空间算术，分别对应 [118](https://cwe.mitre.org/data/definitions/118.html)、[805](https://cwe.mitre.org/data/definitions/805.html) 和 [131](https://cwe.mitre.org/data/definitions/131.html) 的一个条件。示例只做绘图计算，不执行实际读写或分配，不识别真实接口或判断可利用性。用 `python -m evaluation.quality.joint_study` 重算留档评分。
