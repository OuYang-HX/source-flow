# 路径、对象与名字绑定

[结果清单](results/routes/summary.json) · [累计矩阵](results/routes/overview.csv) · [按位置计数](results/routes/coverage.json) · [三平台回执](results/routes/verification21.json)

0.21 增加了 6 项按需查询。原有 `--facts all` 与默认 PR 选择不变。定位到需要复核的表达式后，把调用者能确认的前提一起传给分析器。有前提的答案保留复核标记。

## 从一个位置询问路径

下面的约定要求绘制前先描边。两条语句由调用者指定，无需让引擎猜函数名的含义。位置是文件内 UTF-8 半开区间。

```python
from jstring import Inspector

text = "# 色彩\ndef shape(wide):\n    if wide:\n        trace()\n    paint()\n"
view = Inspector({"panel.py": text})

def span(token):
    start = text.encode().index(token.encode())
    return {"start": start, "end": start + len(token.encode())}

contract = dict(events=[dict(**span("trace()"), next=[1, 1])],
                initial=0, phase="before", allowed=[1])
row = view.assess("panel.py", **span("paint()"), fact="event_protocol", contract=contract)
fact = row["facts"]["event_protocol"]
assert fact["status"] == "mixed"
```

初态 0 表示尚未描边。每次访问描边语句，无论原态为 0 还是 1 都进入 1。绘制前既有 0 也有 1。`witnesses` 给出块路径。普通控制流图上每次分支独立，假设调用正常继续。若条件相关，图上路径可能在实际输入中无法到达。状态、事件或图超过预算时返回未知。`unreachable` 单列，不能当作所有路径满足。

这一接口借鉴 [Strom 与 Yemini 的类型状态](https://research.ibm.com/publications/typestate-a-programming-language-concept-for-enhancing-software-reliability)。事件及其对象身份由调用者显式确认，分析器检查输入与源码位置的一致性，求解图与状态机的可达组合。Java 对象查询参考了[按接收对象区分上下文](https://www.cs.rpi.edu/~milanova/docs/issta02.pdf)的思想，在小型有限域上保留分配与调用信息。它不推断开放世界中所有可能的别名。

## 外部对照

| 任务 | 固定分母与结果 | 未解决项 |
| --- | --- | --- |
| [PointerBench](pointer_bench.md) | 45 文件 120 对。74 对能比较，新查询单独答出 34 对。原两项合计 22 对，互不冲突的新旧结论合并后 47 对。净增 6 对相同、19 对分离。原有答案全部保留 | 9 对相同和 18 对分离仍未知。另有自比较 35、空值 3、路径 3、基础类型 3、标注冲突 2，均未进入 74 对 |
| [mypy v1.18.2](public_python_bindings.md) | 112 处读取。78 个目标警告中的缺失或混合提示从 32 增至 53，新增 8 个缺失和 13 个混合，原 32 个保留 | 9 个判为已赋值，16 个未知。26 个静默点中 16 个已赋值、1 个混合、9 个未知。另有 4 个其他错误和 4 个被抑制项 |

[逐对关系](results/routes/pointer.json)与[逐行提示](results/routes/mypy.json)分别正序、逆序重放。两者都已在此前工作中看过。公开静态检查器的诊断有自己的语义，静默没有证明一个位置一定正确。这些数据用于检查迁移，不能换算为生产上漏洞的误报率和漏报率。

## 独立练习和适用范围

| 查询 | 评估结果 |
| --- | --- |
| [object_paths](object_paths.md) | 109 个 Java 快照中 92 个与不依赖引擎的对象模型相符，17 个保护位置未决。另测 6 个历史快照。原 aliases、identities 在这一严格问题上各有 1 个精确、5 个较宽答案。aliases 还对 2 个保护项给出了结论 |
| [exception_routes](exception_routes.md) | 149 个显式异常中 127 个结果可核对，Java 62、Python 65。35 个保留原异常，40 个替换为其他异常，34 个返回，18 个正常落下。另有 22 个保护项及 8 个历史快照 |
| [declaration_binding](declaration_binding.md) | 81 个 Python 跨文件调用中的 40 个在导入前提下可判定，其余 41 个保留未知。另有 9 个历史样例 |
| [module_bindings](module_bindings.md) | 82 个模块读取中 52 个在明确的初始名字与内建假设下可判定，30 个保护项。缓存另做 1,513 个差分核对，未计入语义分母 |
| [event_protocol](event_protocol.md) | 1,165 个查询含 913 个建模和 252 个保护。取到 2,143 条见证，其中 670 条重复到达。旧查询可表达的 152 项新旧均吻合。公开接口可直接核对 1,039 项，另有 63 个仅类型接口、9 个表长度不齐、54 个格式拒绝 |
| [assertion_paths](assertion_paths.md) | 554 项中 492 个可判定、61 个保护、1 个源文件拒绝。539 项经公开接口，8 个仅类型接口，6 个格式拒绝。旧 guards 对原语句的 166 个可比项均未决，把断言改写为条件后可答出这 166 项 |

[首轮差异记录](results/routes/first.json)可由发布响应恢复首轮原始字节。Java 异常增加假设说明，两个未决断言的原因文字变化，未改变判定。时间、引擎标识和重放顺序单独保存。测试逐个重建及校验。对重复调用字节一致的两套大响应只存一份事实，恢复时重新验证原始摘要。

## 与 CWE 名录的关系

[生命周期练习](lifecycle.py)用九种语法、五个约定各八组，分别检查准备和使用的顺序、归还后再用、单次票据重复使用、退出未归还、重复归还。360 个教学观察都与独立事件串的判断一致。它们在通用协议实现后编写，正式预测前纠正了两个无效计划，保留[原登记](results/routes/life21-pre.json)和[最终登记](results/routes/life21-lock.json)。不将它们当成盲测。显式异常仅在要求无外层处理的边界下计入 248，替换异常同样属于异常退出。断言可达性无法证明外部可控性和后果，未给 617 记分。

[20 条中性位置规则](results/routes/route-anchors.yml)用 ast-grep 0.51.4 选取 509 份片段的观察位置和事件。3,591 次捕获中，1,562 个所需位置全部匹配，另有 2,029 个未标位置。位置与约定分别检查。487 个不同观察在两个方向都有可核对结果的组合中，新增 47 格，另外 22 个异常保护单列。每一格保留正负例和未知数，带前提的反例仍送复核。

[全表](results/routes/census.json)的 957 个现行编号中，79 个有语法练习，51 个有专项事实练习，6 个有固定 Java 规则下的场景测量，821 个仍空缺。按 11 种语法共 10,527 格，666 格语法、189 格专项、6 格场景测量、263 格范围外、9,403 格待核。MITRE 直接点名的 391 格中 296 格待核。同一编号下的其他语言和近邻编号不会自动继承成绩。

## 增量开销

两版复用同一个未改文件的语法树时，可以借用有界函数列表和局部图。新快照仍单独解析声明与求解跨文件事实。共享的对象不包括可变的输出记录。专门测量的[输入登记](results/routes/review-registration21.json)、[试跑](results/routes/review21-pilot1.json)、[正式逐次数据](results/routes/review-routesengine.json)都保留。正式测试在一台 Linux 机器固定处理器，六对进程交替次序，每种情形每版共 24 次。每对结果摘要一致。耗时为毫秒。

| 变更场景 | 0.20 中位 | 0.21 中位 | 0.20 P95 | 0.21 P95 |
| --- | ---: | ---: | ---: | ---: |
| Java 64 个跨文件调用位置 | 35.007 | 29.872 | 39.641 | 35.212 |
| Python 64 个跨文件调用位置 | 34.367 | 29.194 | 39.719 | 32.499 |
| Java 128 个配对位置 | 72.957 | 65.214 | 75.303 | 73.904 |
| Python 128 个配对位置 | 71.202 | 57.895 | 82.361 | 63.039 |
| Java 32 文件全部编辑 | 19.744 | 19.558 | 23.596 | 22.723 |
| Python 32 文件全部编辑 | 20.177 | 18.821 | 23.736 | 22.166 |

两组 64 位置的 Python 跟踪峰值中位数各增加约 6 KiB，未计入原生解析器。另用既有 `state` PR 工作负载 48 对，耗时中位数 20.170 → 20.189，P95 为 25.382 → 25.568。该组看不出明确提速。两台 Linux 和一台 Windows 上的 [NIST #111](https://samate.nist.gov/SARD/test-suites/111) 28,881 个场景和同数模拟 PR 重放使用原有规则和默认策略，逐例摘要不变。早期 176 份响应在校验并剥离引擎标识及其派生摘要后相同。新增练习没有降低这项基准的误报或漏报。

## 复现

使用 Python 3.13 和项目锁文件。查询及发布回执测试可离线运行。[PointerBench](pointer_bench.md) 和 [mypy](public_python_bindings.md) 使用前版指定的精确输入与许可证。重放另需 ast-grep，目录 `Q21` 须为空或不存在。`Q13` 至 `Q20` 表示同一引擎按[上期说明](origins.md)重放的各面板目录。计时参数使用两个独立版本的项目根目录。

```sh
python -B -m evaluation.quality.catalog 772 go
python -B -m unittest discover -s tests -p 'test_route*.py'
python -B -m evaluation.quality.routes --pointer "$POINTER" --mypy "$MYPY" --out "$Q21"
python -B -m evaluation.quality.route_evidence "$Q13" "$Q14" "$Q15" "$Q16" "$Q17" "$Q18" "$Q19" "$Q20" "$Q21"
python -B -m evaluation.quality.review_cost "$V020" "$V021"
python -B -m evaluation.quality.benchmark "$V020" "$V021"
```

原始 0.19 与 0.20 引擎需用本期评测代码加各自的 `jstring` 目录分别运行 `evaluation.quality.routes --reference 0.19 --out ...`、`--reference 0.20 --out ...`，两者使用不同的子集，不合并计算。
