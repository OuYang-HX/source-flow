# 0.91 · 按接收端的格式判断文本

[分隔符题](separator_cases.md) · [边界题](framing_cases.md) · [规则](results/structure/calls.yml) · [计分](structure_study.py) · [实测](results/structure/checks.json)

在绘图标签里，`red||blue` 会分开两条记录，`'red||blue'` 作为整体引用，`red^||blue` 只留下一个未转义的竖线。即使两个竖线来自不同的拼接片段，分析也按完整的布尔分支结果判断。

选择传给绘图函数的完整实参。使用 `review --capture X --facts text_structure --contract '{"model":"separator","token":"||","quote":"~","escape":"^"}' --format context --queue text-structure` 时，引用区使用 `~`，其余设置和上例相同。下面的 Python 选项示范如何指定单引号。

```python
from jstring import Inspector, Request

code = """def paint(day):
    a = "red^|"
    if day: a = "red|"
    x = a + "|blue"
    draw(x)
"""
start = code.encode().rindex(b"x)")
options = dict(model="separator", token="||", quote="'", escape="^")
view = Inspector({"paper.py": code})
reply = view.decide(Request("paper.py", start, start + 1, "text_structure", options))
```

`matching` 为 `[1]`。若只问第一个形参能否改变解析结果，则给 [`input_influence`](../../docs/input-influence.zh.md) 指定 `dict(options, model="structure", check="separator", mask=1)`。两个问题可交给一次 `decide_many`。引号与转义字符是显式指定的不同单字，不使用正则表达式。`quote` 开关引用区，`escape` 在引用区内外都令下一码点作为普通文字。`token` 长 1 至 8 个 Unicode 码点。未应用规范化。

| model | 必填选项 | 满足条件的行 |
|---|---|---|
| separator | token、quote、escape | 引用区外出现完整且未转义的分隔符 |
| leader | token | 连续出现在开头的标记不是恰好一次 |
| quote | quote、escape | 末尾仍在引用区 |
| escape | escape | 末尾有未配对的转义符 |
| balance | open、close、quote、escape | 某一前缀多出右括号或结尾仍有未闭合分组 |

只判断显式选定的一种语法。对 `separator` 和 `balance`，未闭合引用和悬空转义均返回未知。`quote` 也要求转义完整。分组嵌套上限为 32，单次至多观察 65,536 个文本码点，沿用有限文本求值的其余限制。任一到达路径未解时，整个问题留待复核。`text-structure` 队列仅暂缓具有完整否定证据的记录。

## 练习范围

采用一门不执行的绘图格式。上游提供布尔输入，控制单个标签的内容。下游按指定符号区分[参数](https://cwe.mitre.org/data/definitions/141.html)、[属性值](https://cwe.mitre.org/data/definitions/142.html)、[记录](https://cwe.mitre.org/data/definitions/143.html)、[逻辑行](https://cwe.mitre.org/data/definitions/144.html)、[图层区段](https://cwe.mitre.org/data/definitions/145.html)和[绘图表达式](https://cwe.mitre.org/data/definitions/146.html)。每条数据原本只应占一个位置。另核对[引导标记](https://cwe.mitre.org/data/definitions/148.html)、[引用边界](https://cwe.mitre.org/data/definitions/149.html)、[转义状态](https://cwe.mitre.org/data/definitions/150.html)和[成对分组](https://cwe.mitre.org/data/definitions/157.html)。转义题只检查最后一个转义符会不会把接收端追加的下一码点当成文字。没有模拟真实外部命令、解释器或具体产品。没有按父子关系推导其他编号。

每个问题覆盖 Java、JavaScript、TypeScript、TSX、ArkTS、Python 和 Go。其他语法仍未验证。每个问题各 84 题，校准和留出各半，七种语法复用配方。合计 840 个标注位置，另有 112 个未标注调用不计分。普通题核对匹配行及输入影响，保护题要求未知并送审。

| 处理 | 普通题 TP / FP / FN / TN | 保护题保留 | 总送审 |
|---|---:|---:|---:|
| 仅定位 | 280 / 280 / 0 / 0 | 280 / 280 | 840 |
| 按指定结构分流 | 280 / 0 / 0 / 280 | 280 / 280 | 560 |

Linux 单轮定位 136.6 ms，独立检视 535.0 ms，普通简报 25.7 ms，队列简报 56.3 ms。全部简报由 538,436 降至 506,252 字节，只发送非空页时为 414,132 字节。用 `python -m evaluation.quality.structure_study` 离线重放。
