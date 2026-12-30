# 0.46 规则循环的次数、增长与复核

[事前登记](nest_plan.md) · [次数题](nest_cases.md) · [增长题](drawing_degree.md) · [完整结果](results/nest/observations.json) · [实测耗时](results/nest/timings.json) · [验证记录](results/nest/verification47.json)

## 如何接到原有匹配

选中最外层 `for` 的精确 UTF-8 半开字节区间。对同一个快照，可以先求一次公式，再给不同输入规模和预算。假设某个绘图步骤按每次进入最内层绘制一个点计。

```python
from jstring import Inspector, Reason, Request

code = b"def draw(n):\n    for i in range(n):\n        for j in range(i+1):\n            pass\n"
view = Inspector({"draw.py": code})
where = "draw.py", code.index(b"for"), len(code)-1, "loop_work"
answers = view.decide_many([
    Request(*where),
    Request(*where, {"size": 7, "maximum": 27}),
    Request(*where, {"maxDegree": 1}),
])
for decision in answers:
    if decision.reason == Reason.SOLVED:
        print(decision.answer["facts"]["loop_work"])
    else:
        print(decision.reason.value, decision.diagnostics)
```

本例区间为 [17, 81)。在相同字节的源文件上也可用 `source-flow inspect draw.py --start 17 --end 81 --facts loop_work --contract '{"size":7,"maximum":27}'`。已有 ast-grep 记录可以直接取 `range.byteOffset`。规则只按语法找循环，参见[十个规则文件](results/nest/rules)。把同一条内层记录再当作另一道外层题会重复计数。

- `coefficients` 返回二项式基底系数。`["0","1","1"]` 表示 0 + n + n(n−1)/2，`degree` 为 2。`totalCoefficients` 是每个循环体的进入次数之和，本例为 `["0","2","1"]`。以字符串保存精确非负整数。
- `{"size":7,"maximum":27}` 比较最内层进入次数。这里 `count` 为 28，`totalCount` 为 35，`comparison` 为 `exceeded`。上限可用非负整数或规范十进制字符串，至多 78 位。恰好等于上限时返回 `within`。
- `{"maxDegree":1}` 比较所有层合计的多项式次数，取值 0 至 6，恒零按 0 处理。这里 `totalDegree` 为 2，超出线性预算。外层 n 次、内层恒空时，最内层次数是零，所有层合计仍为 n。
- 无契约时只给出公式和证据。证据中有计数器声明和上界位置、是否包含终点、依赖哪个外层下标。会话内只复用该函数的不可变公式，不缓存外部预算。默认 PR 和 `all` 不触发这项计算。`review` 默认隐藏精确计数与系数。只有在假设成立、预算适用且完整求得 `within` 时才可根据此项约定移出复核。其他情况保留。

## 算法和适用范围

循环从零开始，步长为一。上界为形参、常数或之前某层的一个索引。每个索引只依赖一个上界，因此固定父索引后，不同子树的可选组合数相乘。反向求和利用[二项式恒等式](https://dlmf.nist.gov/26.3)，对 k 从零到 b−1 的 C(k,d) 求和得到 C(b,d+1)。包含终点时多加 C(b,d)。相乘后在 0 到次数上界的整数点取值，用前向差分恢复二项式系数。每个前缀描述该层的进入次数，至多六个前缀求和。中间量使用精确整数。工作量由层数和语法规模决定，无需展开 n 次循环。

只认一个普通整数形参、函数体只有一条循环链的子集，末层可空、Python 为 pass，或把索引复制给全新局部变量。假定程序符合语言规则、从函数入口正常执行、输入落在明确整数域内。预处理、异步、控制流跳出、重写控制变量、复用下标、复杂表达式及未建模的结构交给复核。不会构建、导入或执行目标程序。

| 语法 | 前提及位置 |
|---|---|
| Java | 普通类的 int 形参 void 方法，标准[基本 for](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.14.1) |
| JS、TS、TSX、ArkTS | 顶层函数，原始 Number 整数，let 计数，带注解时只认 number |
| Go | 顶层函数，预声明 int，三段式 [for](https://go.dev/ref/spec#For_statements) |
| Rust | 顶层 i32 函数，支持[两种区间端点](https://doc.rust-lang.org/reference/expressions/range-expr.html) |
| C、C++ | 单独的普通 int 参数 void 函数，没有预处理影响。常数与规模最多 32,766，保证包含上界后的自增也能放进可移植 int |
| Python | 单独的函数，标准整数和内置 [range](https://docs.python.org/3/library/stdtypes.html#ranges)，不接受遮蔽 |
| SQL | 此处未定义过程式循环问题 |

其他语法的规模和常数上限为 1,000,000。函数或所要求的独立单元上限为 65,536 字节、2,048 个语法节点、64 层语法深度。语法或绑定不在范围时返回 `unsupported`，超过资源上限时返回 `exhausted`，不合法的契约由 `decide` 报 `invalid_input`。多项式描述这个抽象模型中的进入次数。判断墙钟、内存、编译器是否消除空循环、输入是否可控和业务是否可接受仍需额外证据。

## 首次验证

[引擎与评分口径](https://github.com/OuYang-HX/source-flow/commit/7798e68ae9f792cde5f872e8bc41509b58529007)在[引入两套题](https://github.com/OuYang-HX/source-flow/commit/1e7fd13ec74d2fb34d9157d07cc2f7720fdfab81)前固定。独立出题者先封存摘要，在开发期间没有把样例或标签发给实现者。每组的相同数学结构有多种语法表达，不能把跨语言复本看成独立抽样。按普通题的显式预算判正负。语法基线保留命中，精化保留超预算和未知。未命中造成的正例遗漏也要计入。两套题目标区间全部命中。

| 分母和策略 | 送审 | TP | FP | TN | FN | 未知 |
|---|---:|---:|---:|---:|---:|---:|
| 最内层次数，语法基线 | 1,140 | 180 | 960 | 0 | 0 | — |
| 相同输入，加显式次数预算 | 180 | 180 | 0 | 960 | 0 | 0 |
| 所有层合计次数的增长，语法基线 | 240 | 120 | 120 | 0 | 0 | — |
| 相同输入，加最大多项式次数 | 120 | 120 | 0 | 120 | 0 | 0 |

次数板共有 700 个语法位置，290 个指定目标。240 道常规题的 1,140 行精确次数和预算判定一致。另有 50 道保护题共 250 行全部拒答。若保护题也送审，实际保留 430/1,390 行。增长板共有 850 个语法位置，240 个目标，240 个多项式次数和 1,920 项独立总次数核对一致。两台 Linux 与 Windows 的完整响应摘要相同。[原始应答](results/nest/answers.json.gz)包括所有目标上的逐项结果。顺序、逆序批量和单项必须相同。

[目录](results/nest/overview.csv)为 407 增加 10 个条件事实格，为 834 增加 8 个，原 Java、Python 两个 834 格保留，补充数据单独列出。193/957 个现行编号有练习，7 个有公开教学计分、107 个有条件事实、79 个仅有语法例对，余下 764 个仍缺证据。这里仅比较[迭代次数](https://cwe.mitre.org/data/definitions/834.html)与[工作量增长](https://cwe.mitre.org/data/definitions/407.html)的明示条件。没有将课堂结果计入实际缺陷计分。

## 时间和复核

按[登记](nest_plan.md)做 24 轮轮换，每轮 290 个小片段，含拒答。表中为每轮合计的中位数 / P95，单位毫秒。计时排除定位、序列化、解释器启动和核验。

| 设备 | 创建对象并首次询问 | 重复原查询 | 仅改输入规模 |
|---|---:|---:|---:|
| Linux A | 50.317 / 51.140 | 12.171 / 12.504 | 11.250 / 11.697 |
| Linux B | 86.276 / 91.413 | 22.522 / 23.460 | 21.841 / 22.906 |
| Windows | 74.815 / 78.200 | 17.401 / 18.077 | 16.340 / 17.035 |

Linux A 的 `state` PR 另测 192 对，从 20.296 变为 20.258 ms，P95 从 26.057 变为 25.751 ms。显式 state 与 constraints 首次中位从 131.992 升至 132.912 ms，重复从 6.265 升至 6.349 ms。reachability 首次从 119.878 变为 119.713 ms，重复从 2.491 变为 2.481 ms。这些小变化不足以说明总体提速。

在项目根用 `python -B -m unittest discover -s tests -p 'test_nest*.py'` 重新计算。设置 AST_GREP 和 CWE_GRAMMARS 后可验证实际定位。用 `python -B -m evaluation.quality.catalog 407 Rust` 查询目录。完整观察重算为 `nest_study.observations(binary=..., grammars=...)`，时间重算为 `nest_study.timings()`，两个模块均在 `evaluation.quality` 下。
