# 追到当前调用返回的那个实参

同一个选择函数可以在不同地方接收相同数值。检视时通常关心某次调用的返回值从哪里来。0.58 在 `argument_sources` 上增加显式约定 `{"returns":"parameters"}`，遇到直接返回形参的助手时，沿本次调用的对应实参继续向上查。默认查询仍把调用视为未展开的终点。

## 一次查询

```python
from jstring import Inspector, Request

source = b"""def pick(x,y): return y
def draw():
    col = 7
    row = pick(1,col)
    dot = pick(2,row)
    return dot
def other(): return pick(3,99)
"""
start = source.rindex(b"dot")
view = Inspector({"a.py": source})
answer = view.decide(Request("a.py", start, start + 3, "argument_sources",
                             {"returns": "parameters"}))
report = answer.answer["facts"]["argument_sources"]
assert report["complete"]
path, = report["paths"]
position = path["terminal"]["site"]["byteOffset"]
assert source[position["start"]:position["end"]] == b"7"
links = [step for step in path["steps"] if step["kind"] == "return-argument"]
assert [link["index"] for link in links] == [1, 1]
```

`dot` 先追到 `row`，再追到 `col` 和写下的 `7`。两条返回边的索引都为 1，表示第二个实参。另一次调用中的 `99` 没有进入这条路径。`call`、`argument`、`formal`、`returned` 和 `target` 分别给出调用、实参、形参声明、返回读取和函数定义的 UTF-8 半开字节区间。

[实现](../../jstring/argument_returns.py)支持 Java、Python、JavaScript、TypeScript、TSX、ArkTS、Go、Rust、C、C++ 的有限标量写法。只接受同文件可唯一解析的直接调用和未改写的形参。Java 限同类静态方法，实参限能确认已赋值的局部读取或小整数字面量。假定源码有效，模块绑定稳定，不推演动态替换。不会启动编译器、运行所给程序或自动寻找未提供的文件。SQL 没有这一局部调用模型。

一次调用最多 8 个实参。每个查询分别限制到 6 层调用、32 个函数、64 条路径、256 个输出位置和 8,192 个工作单位。每条新的返回边占 5 个位置。遇到不支持的绑定、循环、截断或未展开调用，要看 `complete`、`reasons` 和各终点的 `kind`。即使结构路径完整，也不能判断执行时会走哪条路、输入是否可控或对象内部如何变化。

## 有哪些证据

[协议](axis_plan.md)在打开[独立题面](axis_cases.md)前冻结。ast-grep 的标识符规则和独立语法遍历都选中 7,260 个位置，其中 280 个是题目指定的目标。其余位置没有标签。三台机器的旧引擎和新引擎默认回答相同。按[评分器](axis_grading.py)比较完整路径多重集，含终点和有序返回边。未决不计正确。

| 同一批 240 道普通题 | 默认 | 展开直接返回 |
|---|---:|---:|
| 完整正确 / 错答 / 未决 / 漏定位 | 0 / 0 / 240 / 0 | 240 / 0 / 0 / 0 |
| 路径匹配 / 缺失 / 多余 | 0 / 360 / 0 | 360 / 0 / 0 |
| 送审 / TP / FP / TN / FN | 240 / 120 / 120 / 0 / 0 | 120 / 120 / 0 / 120 / 0 |

队列只问一个指定数字的**位置**是否可能是终点。存在和未决均送审。两组的另外 40 道保护题都定位且拒答，无已知退步。10 种语法共用题型，不能按 280 个独立项目解读。没有改动 CWE 目录或公开样本得分。

## 代价

在每台设备上配对 24 轮。每轮合计 280 道题，首查包含建立 Inspector，复查使用相同快照。配对比取每轮新旧耗时之比的中位数。区间不含定位、评分、写盘和启动解释器。

| 设备 | 首查中位 ms | 首查 P95 ms | 首查配对比 | 复查中位 ms | 复查 P95 ms | 复查配对比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 147.714 → 233.934 | 173.614 → 266.656 | 1.5614 | 9.526 → 84.104 | 12.220 → 88.562 | 8.8262 |
| Linux B | 245.996 → 396.294 | 270.985 → 411.754 | 1.6089 | 15.797 → 144.001 | 20.636 → 147.496 | 9.0446 |
| Windows | 298.262 → 473.031 | 359.992 → 537.150 | 1.5455 | 18.159 → 173.573 | 22.332 → 199.165 | 9.3458 |

基线停在调用点，已有的默认结果可以缓存。0.58 对显式请求逐次构造独立查询，复查增幅最大。需要返回来源时才开启此选项。Linux A 另测 192 对指定 `state` 的增量检视。中位数 19.139 → 19.163 ms，P95 为 23.486 → 23.82 ms。该组只编辑单个 Python 文件 100 个函数中的一个。

[逐项判断](results/axis/observations.json) · [完整耗时](results/axis/timings.json) · [三端核验](results/axis/verification59.json) · [复算入口](axis_study.py) · [回归检查](../../tests/test_axis_release.py)
