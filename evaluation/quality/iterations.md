# 循环体进入次数与显式预算

[iterations](../../jstring/iterations.py) 统计一次激活中循环体的进入次数，前提是执行已经到达首次测试或进入迭代语句。最后一次失败测试不计入次数。该结论不保证函数会被调用，也不估计实际时间、内存或系统负载。

| 例子 | 结论 | 显式预算 | 判断 |
| --- | --- | ---: | --- |
| 从 1 开始，`n < 7`，每次加 3 | 2 次 | 2 | `within` |
| 从 1 开始，`n <= 7`，每次加 3 | 3 次 | 2 | `exceeded` |
| `range(8, 1, -3)` | 3 次 | 3 | `within` |
| `range(8, 1, 3)` | 0 次 | 0 | `within` |
| Python 从 2 开始，`n != 5`，每次加 2 | 持续 | 100 | `exceeded` |
| Java `int` 从 2 开始，`n != 5`，每次加 2 | 可能回绕，未知 | 100 | `unknown` |
| `range(0, 0, 0)` | 步长非法，未知 | 0 | `unknown` |

`describe(flow, file, node, unit)` 优先采用选中的最内层循环，选中整个函数时要求唯一目标。`kind` 为 `iteration-count`。`status=finite` 时 `bounded=true`，`count` 为规范的非负十进制字符串，避免长整数经过 JSON 或下游工具时损失精度。`status=persistent` 时 `bounded=false`，表示在给定语义模型下持续进入循环体。两类结论均有 `complete=true`、`proof` 和 `evidence`。未知时 `complete=false`、`bounded=null`、`status=unknown`，`reasons` 说明证据不足的原因。持续与未知均没有 `count`。

`check_budget(flow, file, node, unit, *, maximum)` 必须明确提供包含端点的上限。只接收 0 至 `10^78 - 1` 的普通整数或规范 ASCII 十进制串，拒绝布尔值、带符号、空白或多余前导零的字符串。非法值引发 `ValueError`。返回同一类事实并增加 `verdict`。次数恰等于上限属于 `within`，持续循环超过任意允许的有限上限，未知保持 `unknown`。没有默认阈值。结果不回显预算、源码名称或起止值。需隐藏精确次数时只需去掉 `count`。超出预算只说明在调用方指定的课堂契约下次数过多，不据此判断程序缺陷。

## 证明与假设

[已有单计数器分析](../../jstring/loops.py)检查 Java 和 Python 的控制流、循环入口、变量绑定与到达定义。它要求循环体和更新沿单一路径回到测试点。先复用其终止或持续证明，有限时才读取已核实的初值、边界和常量平移步长。适用语法见 [Python 循环语句](https://docs.python.org/3/reference/compound_stmts.html#the-while-statement)、[Java while](https://docs.oracle.com/javase/specs/jls/se25/html/jls-14.html#jls-14.12) 和 [Java for](https://docs.oracle.com/javase/specs/jls/se25/html/jls-14.html#jls-14.14.1.2)。按 [Java int 范围与运算](https://docs.oracle.com/javase/specs/jls/se25/html/jls-4.html#jls-4.2.2)检查最后一次更新，无法排除 32 位回绕时不外推数学整数结果。

初始测试为假时次数为 0。初始测试为真且已证明有限时，设 `d` 为起点与界限之差的绝对值，`s` 为非零步长的绝对值。

| 条件 | 次数 |
| --- | --- |
| 严格小于或大于 | `1 + (d - 1) // s` |
| 小于等于或大于等于 | `1 + d // s` |
| 不等于，且已证明能到达边界 | `d // s` |
| 等于，且更新会改变计数器 | 1 |

对非零次数再检查最后一次进入时测试为真、下一次为假。Python 的不等式向外移动、无法命中目标的固定余数或真值恒定等情况，只有在原分析已经证明持续时才给出持续结论。提前退出、非单调更新、动态界限和不明确的初值等均保留未知。

另外支持普通 Python 模块中受限的 [range](https://docs.python.org/3/library/stdtypes.html#range)。假设使用标准内建名称空间，运行环境没有从快照外替换内建对象、全局变量或迭代行为。按 [Python 名称解析](https://docs.python.org/3/reference/executionmodel.html#resolution-of-names)检查整个函数的绑定，包括循环之后的赋值。限定模块只包含一个普通顶层函数。函数名、简单形参、循环目标和可选累加器均为无歧义的 ASCII 标识符。导入、装饰器、闭包、名称遮蔽和动态绑定都不能得到该证明。

`range` 只接受一至三个位置参数，使用带可选正负号的十进制整数常量。省略起点时取 0，省略步长时取 1。零步长会抛出异常，因此不能按空区间计数。正步长按严格小于终点计，负步长按严格大于终点计。使用现有语法树、控制流图和绑定，函数体只允许孤立的 `for` 加 `pass`，或在循环前初始化独立局部整数、每次加减当前迭代变量、循环后可选返回该累加器。不计算累加结果。

整个过程不执行目标代码，不构造目标序列，不依赖其长度可以装入机器整数。计数使用固定次数的整数运算，与推导出的循环次数无关。源码结构和定义检查仍需遍历受限的语法和控制流。单元最多 8,192 个语法节点及 256 KiB。沿用已有循环上限，单循环最多 512 个语法节点、循环体最多 32 个块。新增 `range` 模块最多 512 个语法节点及 16 KiB，单个整数最多 76 位，结果最多 77 位。证明假设正常执行，不考虑外部中断、资源耗尽或快照外的动态改写。

## 预登记与复核

[手写清单与计分](iterations.py)在实现前锁定 125 条源码选择、状态与次数、301 个明确预算及预期判断。对有限样例分别给出等于、超过次数的预算，次数为正时另给少一次的预算。持续与未知样例使用 0 和最大的受理预算。查询只收到源码和预算，预测后才对照标签。重复输入、选择失败、复查不稳定或预算改变底层结论都会中止评分。

旧查询基线采用加入本模块前的 `loops.describe`。较早的 0.12.0 包没有该接口。表中旧查询检查是否有界或持续，未提供精确次数。新查询要求状态、有界性、次数是否存在以及精确十进制串同时吻合。

| 组别 | 查询 | 旧有界 / 持续 / 未知 | 新事实吻合 |
| --- | ---: | ---: | ---: |
| 单计数器 | 38 | 34 / 4 / 0 | 38 |
| 空循环与其他形式 | 13 | 5 / 8 / 0 | 13 |
| 大边界和最后一步 | 6 | 6 / 0 / 0 | 6 |
| range | 20 | 0 / 0 / 20 | 20 |
| 局部整数求和 | 4 | 0 / 0 / 4 | 4 |
| 未知对照 | 44 | 0 / 0 / 44 | 44 |
| 合计 | 125 | 45 / 12 / 68 | 125 |

新查询给出 69 个精确有限次数和 12 个持续结论，44 个未知对照均未作确认。预算比较有 138 个 `within`、75 个 `exceeded`、88 个 `unknown`，全部吻合。[专项测试](../../tests/test_iterations.py)还按已知长度反推端点，覆盖闭开边界、超大步长、内层选区、遮蔽、快照独立性及无效预算。结果来自有限教学样例，不代表实际工程中的覆盖或错误率。

旧版和待验版共享同一份既有源码与依赖。先在隔离目录冻结，再加入新模块。输出文件采用独占创建。

```sh
python -B -m evaluation.quality.iterations --mode freeze --cases oracle.json
python -B -m evaluation.quality.iterations --mode baseline --cases oracle.json --out baseline.json
# 加入待验模块
python -B -m evaluation.quality.iterations --mode baseline --cases oracle.json --out replay.json
python -B -m evaluation.quality.iterations --mode iterations --cases oracle.json --out result.json
python -B -m unittest discover -s tests -p test_iterations.py
```

Linux、Python 3.13.5，每轮 125 个查询。初查计入创建快照、精确选择和首次证明，复查使用同一快照。冻结旧查询首次单轮累计 66.49 / 5.03 毫秒。同一进程预热一轮，再交替次序测量七轮，逐轮核验答案。旧查询初查和复查中位耗时为 44.49 / 3.86 毫秒，新查询为 47.10 / 6.49 毫秒。另测 301 次独立预算查询共 16.58 毫秒，包含重查证明与一致性核对。直接函数计时未包含公共入口缓存。

- 输入和预算摘要为 `403d9b23e215ef4de38af4cb21d9ac7f1685b400970c0be8e20164bf902dc57f`。
- 含标签清单摘要为 `8e01f7ab255cc2f45675528cc59c2ca69eee141b9209163d70c141441e291597`。
- 旧进度结论与重放摘要均为 `706c8ab0956899e3059d4630d2aa4ad11e39cecb49de5bb8e657ea145e298a38`。
- 新次数和预算判断摘要为 `9467521af1cd5caec17b6e6546859d9ba06cda72d4c94462abf0b10a43bed2a4`。
