# 画布状态与分支判断能否对上

一次操作把画布切换到可绘制状态，后面的 `if` 决定是否画线。只知道画布可能就绪或未就绪、条件可能为真或假，无法判断二者是否总是一致。0.59 的 `guarded_events` 接受 `comparison="condition"`，保留同一次到达时的状态与布尔值。该查询不会从函数名字猜测操作效果。

## 手算与复现

以下完整 Go 文件只作文本。输入 `ok` 为假时，画布仍在状态 0，第二个条件为假。为真时，调用方标明的 `ink()` 把状态设为 1，第二个条件也为真。因此两行输入都一致。条件单独为假不代表出现不一致。

```python
from jstring import Inspector

source = b"""package paint
func ink() {}
func mark() {}
func draw(ok bool) {
    if ok { ink() }
    if ok { mark() }
}
"""

def span(text):
    i = source.rindex(text)
    return {"start": i, "end": i + len(text)}

target = span(b"if ok { mark() }")
rule = dict(initial=0, allowed=[1], phase="before", comparison="condition",
            events=[dict(span(b"ink()"), next=[1, 1])])
view = Inspector({"paint.go": source})
answer = view.assess("paint.go", target["start"], target["end"],
                     fact="guarded_events", contract=rule)
fact = answer["facts"]["guarded_events"]
assert fact["complete"] and fact["status"] == "all"
assert {(w["before"], w["condition"]) for w in fact["witnesses"]} == {(0, False), (1, True)}
```

选中整个 `if` 的 UTF-8 字节区间，使用 `phase="before"`。每一次到达时，比较“当前状态在 `allowed` 中”和“条件为真”。`all` 为每次都一致，`none` 为每次都相反，`mixed` 为两种都有。没有一次到达时返回 `unreachable`。`unknown` 则需继续检视。答案按同一对状态和条件汇总见证，保留输入、路径和支持数。循环可能多次到达，同一个输入也可能支持多个观测。

[实现](../../jstring/event_condition.py)使用已有的状态转移表、控制流和有限布尔输入。最多 6 个不可变布尔参数、8 个状态和 16 个显式事件。事件限可建模的独立无参标记，假定正常返回且无额外影响。JavaScript 的无类型布尔参数需显式 `booleanInputs=true`。语法、绑定、状态或预算不足时拒答。只处理可到达的有限前缀。SQL 无此过程模型。

## 第一轮结果

先冻结[协议](gouache_plan.md)、[位置与证据核对](gouache_probe.py)和[评分](gouache_grading.py)，再读取[独立课堂题](gouache_cases.md)。ast-grep 和语法树遍历对 770 个条件语句位置一致，含全部 280 个目标。其余未标注位置未纳入队列评分。旧引擎和新引擎使用原查询时结果相同。原查询只能报告状态成员关系，在本题中没有足够的联合证据，按未决入队。

| 240 道普通题 | 原查询 | 同次到达的状态与条件 |
|---|---:|---:|
| 精确 / 错答 / 未决 / 漏定位 | 0 / 0 / 240 / 0 | 216 / 0 / 24 / 0 |
| TP / FP / TN / FN | 110 / 130 / 0 / 0 | 110 / 13 / 117 / 0 |
| 送审 | 240 | 123 |
| 送审精确率 | 45.83% | 89.43% |
| 负例入队率 | 100% | 10% |

真值为 120 道始终一致、80 道部分一致、30 道始终相反和 10 道不可达。只要存在一次不一致就算正例。另有 40 道保护题，两个选项均定位并拒答。共核对 558 条见证，未发现退步。各语法有共用题型。此成绩只衡量指定的状态约定，不能推算实际项目效果。

**24 个未决均来自 Go。** [Go 规范](https://go.dev/ref/spec#Package_clause)要求源文件从包子句开始，`bool` 是[预声明的名称](https://go.dev/ref/spec#Predeclared_identifiers)。第一轮 Go 片段省去了包子句，工具无法确认预声明名称是否被遮蔽。这 24 道普通题中有 11 个正例、13 个反例，全部送审。四道保护题也更早因同一前提不足而停止，不能说明已经走到预期的保护分支。

## Go 完整文件的独立复核

[补充协议](gouache_go_plan.md)与[新题](gouache_go_cases.md)使用另一组 32 道普通题、8 道保护题。保留相同引擎、规则、评分和原题结果。补板只含 Go 文件时，首次调用未加载合并规则所需的 ArkTS 语法配置，定位器拒绝启动。复核时一并提交原有定位输入以启用登记的配置，检查全部原位置不变，仅用补板目标查询与评分。

[三端独立结果](results/gouache_go/observations.json)共 118 个位置，40 个目标都命中，核对了 76 条见证。原选项 32 道未决。新选项 32 道精确，其中 16 道完全一致、8 道部分一致、8 道始终相反。TP 16、FP 0、TN 16、FN 0。两组选项下 8 道保护题都正确拒答。此组单列，不回填第一轮分母或覆盖计数。

另把第一轮 Go 片段统一补上 `package paint` 并顺移全部坐标。[事后诊断](results/gouache_go/sensitivity.json)发现 24 个普通题都转为可答，4 道保护题仍拒答。仅用于排查原因，不计分。集成时，原题自测仍查找出题目录的文件，已[只修正读取路径](https://github.com/OuYang-HX/source-flow/commit/3423a3870fd05b416e983df5a003d3ea706b9baf)，三端重跑。

## 性能与目录

全板每次 280 道题，各设备 24 轮成对比较。首次包含创建查询实例，再查沿用原实例。时间为每轮各题耗时之和，配对比为每轮新旧之比的中位数。定位器、评分、磁盘存取和启动解释器不计入。没有混入 Go 补板时间。

| 设备 | 首查中位 ms | 首查 P95 ms | 首查配对比 | 复查中位 ms | 复查 P95 ms | 复查配对比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 41.576 → 91.945 | 46.071 → 103.608 | 2.1987 | 14.666 → 28.534 | 15.905 → 32.077 | 1.9421 |
| Linux B | 74.521 → 154.680 | 80.873 → 159.527 | 2.0736 | 26.812 → 48.225 | 28.932 → 49.779 | 1.7808 |
| Windows | 89.509 → 196.900 | 110.700 → 232.975 | 2.2334 | 31.334 → 58.593 | 39.371 → 75.134 | 1.9942 |

此选项额外计算路径与条件的相关性。Linux A 另测 192 对指定 `state` 的增量检视。中位数 19.151 → 19.174 ms，P95 为 24.437 → 25.177 ms。`state` PR 实验只编辑 100 个 Python 函数中的一个，不覆盖额外的联合查询。保留 P95 变慢的结果。

[MITRE CWE-372](https://cwe.mitre.org/data/definitions/372.html)涉及内部状态的误判。本轮主表只在 Java、JavaScript、TypeScript、TSX、ArkTS、Python、C、C++、Rust 各登记一个[条件事实](results/gouache/projection.json)。依赖明示的状态机，未增加公开教学计分或专用规则数。[原始答卷](results/gouache/answers.json.gz) · [逐项判断](results/gouache/observations.json) · [全部耗时](results/gouache/timings.json) · [文件清单](results/gouache/verification60.json) · [离线溯源](fact_history.md)
