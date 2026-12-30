# 从一次使用回看究竟是哪张色票

同一变量可以在分支上先后指向不同票号。只知道“它可能是蓝票也可能是红票”，不足以说明使用之前是否已经准备好。0.56 可以在每条已建模路径上保留具体的票号和对应状态，再跨过一个直接返回形参的函数。它只为选中的使用位置工作。

## 一个可手算的查询

下面的 JavaScript 只是解析输入。`ready` 和 `draw` 的含义都由调用方明示。每张票初始状态为 0。准备后为 1。使用尚未准备的票进入 2，后续准备也不抹去这次使用。状态 0 与 1 都可接受，所以没使用的另一张票无需先准备。

```python
from jstring import Inspector, Request

helper = b"function pick(a,b){return b;}\n"
body = b"function paint(){let x=17; let y=23; let z=pick(x,y); ready(y); draw(z);}"
source = helper + body
view = Inspector({"paint.js": source})


def where(fragment):
    start = source.index(fragment)
    return {"start": start, "end": start + len(fragment)}


options = dict(tickets=[where(b"17"), where(b"23")], initial=0, allowed=[0, 1],
               events=[dict(**where(b"ready(y);"), next=[1, 1, 2]),
                       dict(**where(b"draw(z);"), next=[2, 1, 2])],
               phase="exit", returns="parameters")
query = Request("paint.js", len(helper), len(source), "alias_events", options)
reply = view.decide(query)
result = reply.answer["facts"]["alias_events"]
print(result["status"], result["states"])
```

结果为 `all [[0, 1]]`。`pick` 直接返回第二个参数，`z` 和 `y` 代表同一张票。对应写入记录的 `returnLink.parameterIndex` 为 1，从 0 开始计数。证据中还给出调用、被调函数、形参与实参的 UTF-8 字节区间。

把源码和标记里的 `ready(y);` 一起改为 `ready(x);` 后，结果为 `none [[1, 2]]`。保持原始示例并去掉 `returns="parameters"` 时，原查询得到 `unknown`。这三个结果都已通过同一版引擎的纯文本查询核对。

## 能跨过哪些函数

支持 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、Rust、C 与 C++。SQL 没有对应的过程模型。`alias_events` 只对显式选择的标量票号建模。每个辅助函数必须在同一文件内可唯一解析，形参为 1 到 8 个简单位置参数，函数体直接返回其中一个。Java 限同类静态方法。语言特定的类型、声明和绑定限制见[实现](../../jstring/ticket_returns.py)。跨语言的保留字检查可以排除部分容错解析结果，仍依赖输入使用合法声明。它不会替代编译器的语义检查。

实参必须是当前路径上已有赋值的局部读取。分支、复制与后来的重绑会改变下一次读取。仅选中的形参槽位可跨路径复用。一次查询最多解析 16 个这类调用，按调用和声明的语法树节点数合计扣除 8192 个工作单位。遇到动态绑定、复杂返回表达式、超限或不明读取时放弃确定结论，继续送审。这里不能替代任意对象的堆别名分析。

## 独立课堂对照

先固定[实现和评测协议](https://github.com/OuYang-HX/source-flow/commit/6910d0afbdf4fd70d310e9bde011fae62c0267ee)，再引入[登记题目](https://github.com/OuYang-HX/source-flow/commit/abdd14fc27439405d1204c78b77ec097d3db1a5f)。每种语法使用 24 个普通输入和 4 项保护。十种语法共用生成结构。定位器在源码中找到 1,880 处普通调用，280 个指定使用点全部命中。两种查询对照的只有这 280 个位置，不能用 1,880 作正反例分母。

| 对照 | 精确 | 未决 | 送审 | TP | FP | TN | FN |
|---|---:|---:|---:|---:|---:|---:|---:|
| 默认票据查询 | 0 | 240 | 240 | 160 | 80 | 0 | 0 |
| 启用形参返回 | 240 | 0 | 160 | 160 | 0 | 80 | 0 |

普通题每题有四行布尔输入。核对联合状态向量及每种向量的输入行数。在新档中，全部通过、部分通过、没有通过的题各 80 个。按[预先约定](badge_plan.md)送审后两类及未决题，因此少送审 80 个。原始语法、登记标签与旧档答复都保留。另核对 360 条形实参关联，以及实际输出的 910 份路径见证，未发现与独立结果不同的见证。见证可合并，数量与输入行总数不同。40 项保护两侧均拒答。

[MITRE CWE-908](https://cwe.mitre.org/data/definitions/908.html)在本练习中只对应“按显式协议准备之前就使用”这一条件。票号本身已有数值。接入者需要给出初始化、复位和使用的准确位置及状态更新。只登记十个条件事实，不据此推断真实工程、未标注 API 或其他资源的检出率。

## 额外开销

每轮对 280 个问题各建一次 Inspector，再在相同快照上复查。两档顺序交替，题组起点轮换。下表给出 24 对各轮合计时间，最近秩 P95 取第 23 小值。配对比为每对新旧耗时比的中位数。首次包含解析和视图创建，不含定位、序列化和验收。

| 设备 | 首查中位 ms | 首查 P95 ms | 首查配对比 | 复查中位 ms | 复查 P95 ms | 复查配对比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 245.250 → 403.327 | 278.990 → 435.146 | 1.6422 | 73.208 → 190.620 | 83.611 → 233.269 | 2.6502 |
| Linux B | 406.093 → 699.270 | 422.796 → 706.713 | 1.7042 | 120.086 → 303.507 | 124.374 → 348.503 | 2.5341 |
| Windows | 539.152 → 873.328 | 587.671 → 916.285 | 1.5849 | 155.807 → 356.551 | 170.192 → 428.163 | 2.3526 |

新档需要解析返回槽位并沿每条可行路径继续更新，旧档在无法判断时就可停止。在这批题上，首次增加的中位时间按每题摊算约为 0.56、1.05 和 1.19 ms。对同一份源码复查时，新旧两档都不再承担首次解析的全部成本。复查耗时比升至 2.35 至 2.65。建议只在有明确标记和稳定绑定的使用点启用，默认检视路径保持原样。

Linux A 另测 192 对指定 `state` 的增量检视。中位数 19.363 → 19.337 ms，P95 为 23.933 → 23.743 ms。工作量为一个 Python 文件的 100 个函数中只改一个，未计入模型检视、Git 或全项目定位时间。

## 离线核对

[完整答复与计时](results/badge/)、[逐语法统计](results/badge/observations.json)和[登记的条件事实](results/badge/projection.json)均可回读。在 Linux 或 Windows 上运行以下测试。如果已配置 ast-grep，还可向 `evaluation.quality.badge_study.observations` 传入 `binary` 路径再核对所有位置。

```sh
python -B -m unittest tests.test_badge_cases tests.test_badge_probe tests.test_badge_grading tests.test_badge_release
```
