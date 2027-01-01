# 0.93 · 追到辅助函数的局部变量

在 [input_influence](../../docs/input-influence.zh.md) 的文本问题中加 `"helpers":"locals"`，允许同文件直接调用的辅助函数在最终返回前有至多八条简单的单次赋值。Java、Python、JavaScript、TypeScript、TSX、ArkTS 和 Go 共用这项约定。`text_shape`、`text_structure` 以及 `argument_sources` 的 `{"boundary":"function","choices":"composed-text"}` 也可加同一选项。

```python
from jstring import Inspector, Request

src = """def ink(base, extra):
    name = base + '!'
    return name
def panel(day):
    x = 'blue'
    if day:
        x = 'red'
    label = ink('gray', x)
    tint(label)
"""
pos = src.encode().rindex(b"label")
q = Request("art.py", pos, pos + 5, "input_influence", dict(model="text", mask=1, helpers="locals"))
f = Inspector({"art.py": src}).decide(q).to_dict()["answer"]["facts"]["input_influence"]
print(f["comparison"])  # stable
```

上例的第二个实参会变化，但没有改变最后的文本。改为 `ink(x, 'gray')` 时，结论为 `changes`。只比较指定布尔输入的有限取值。`stable` 不能证明任意运行环境中的常量性，也不能证明所有其他来源不可控。

解析顺序遵守声明边界。每次调用使用独立的实参环境，即使某个初值未被返回也要检查。支持 Java 显式基本布尔或字符串局部、ECMAScript 单个 let 或 const、Python 简单赋值、Go 的单个短声明。不跟踪再次赋值、递归、动态调用和未解析的副作用。深度、展开和证据预算由整个查询共享。缓存按模式隔离。Go 无返回值过程可用空的 return 提前结束一条路径。

## 同一批定位结果上的两种查询

[人工配方](paint_helper_cases.md) · [独立评分](paint_helper_study.py) · [原始规则](results/paint_helper/calls.yml) · [首次数据](results/paint_helper_initial/checks.json) · [复测数据](results/paint_helper/checks.json)

一次定位 140 个候选，其中 112 个完整调用与实参都符合人工字节范围，其余 28 个未经标注。两种查询按交错次序分别执行实际的 review 和 input-influence 队列。课堂采集双方都显式请求见证行号。最初默认隐藏行号导致采集无法计分，已保留该版脚本历史。判题检查两组可达行与手写表之间的影响关系，不比对返回字符串拼写。

| 指标 | 只认直接返回 | 允许局部变量 |
|---|---:|---:|
| 70 道普通题中明确、未知 | 0、70 | 70、0 |
| 应保留的值变化、仅到达变化 | 28、14 | 28、14 |
| 仍送审的稳定题 | 28 | 0 |
| 保护题未知且送审 | 42 | 42 |
| 总送审 | 112 | 84 |
| Linux 单轮逐份新建 review | 87.6 ms | 195.2 ms |
| 有待审项的页面字节 | 77,250 | 62,709 |

校准和留出各含 35 道普通题和 21 道保护题。首次有效测量中 Go 两道提前退出题未决。基于校准样例修正无返回值过程的类型检查后，在同一批题上回放。留出集已经使用过，复测不作为新盲测。两版均无应送审项漏掉。额外分析需要时间，适合显式用在原有模式无法回答的文本位置。未新增 CWE 证据。

`python -m evaluation.quality.paint_helper_study` 可离线回放。`--capture 新目录` 使用固定版本 ast-grep 另行采集。
