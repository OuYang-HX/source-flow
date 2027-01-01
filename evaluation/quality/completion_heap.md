# Java 对象路径的正常到达、异常和非正常退出

在 `object_paths` 上显式指定 `{"scope":"completion"}`。选择循环体外的普通语句，或整个表达式语句里的调用表达式。从当前方法进入，沿已知的局部赋值、对象字段、标准异常和有界直接调用，检查每个布尔输入能否正常完成所选语句。以声明、调用路径、分配位置和该位置的访问序号区分对象。循环里连续两次到达同一个 `new` 可以产生不同实例。

```python
from jstring import Inspector, Request

code = """class Mural {
    static void paint(boolean deep) {
        Ink first = new Ink();
        Ink last = new Ink();
        try {
            if (deep) throw new IllegalArgumentException();
            first = last;
        } catch (RuntimeException spill) {
            last = new Ink();
        }
        int layer = 1;
    }
}
class Ink {}
"""
mark = b"int layer = 1;"
start = code.encode().index(mark)
request = Request("Mural.java", start, start+len(mark), "object_paths", {"scope":"completion"})
answer = Inspector({"Mural.java": code}).decide(request).answer["facts"]["object_paths"]
```

两个输入都到达。`deep=false` 时相等，`deep=true` 时分离，所以两个引用的关系为 `may`。`paths` 只包含到达的输入。`outcomes` 另列各行的 `reached`、`raised` 或 `bypassed`，`transfers` 记录捕获和迭代的源码位置。默认 PR 报告不输出这些逐行明细。若所有行都绕开选区，可以有 `controlComplete=true` 而别名答案仍为不完整。没有到达不证明引用分离。

- 支持简单 if、三种常见循环、无标签 break 和 continue、直接调用、局部 int 运算、标准异常的有序捕获与重抛、finally。显式非正常退出可被 finally 中的退出覆盖。选择 catch 内部语句时，先观察该点，不提前执行其后的清理。
- 只对已确认的实例字段空引用、int 除余零、受限的标准整数转换等建模隐式异常。未知调用、遮蔽的内置类型、未经支持的转换和自定义处理器可能导致未知。按普通有效 Java、已提供的类型与单线程执行理解，不推断外部故障、并发及资源处理。
- 最多 5 个布尔参数、每个循环每次进入 32 轮、调用深度 12、每行最多 64 次调用或分配操作、32 个对象、64 个字段槽。整个查询有 16,384 个工作单位以及独立语法、证据上限。预算退出不能被源码中的处理器接住，部分路径不用于证明关系。

## 回归结果

[预先登记](completion_heap_plan.md)的两组绘图题各 10 道常规题，全部核对了到达行、相等行和别名关系。另有 8 道保护题全部保留未知。Linux 单次 28 题共 104 ms。

固定的 [PointerBench](pointer_bench.md) 仍按 33 处、74 对打分，另 46 对范围外。单次新模式 52 ms。原结果来自存档，合并只用于离线分析，旧查询不会自动切换模式。

| 口径 | 符合别名标签 | 符合分离标签 | 不一致 | 未判 |
| --- | ---: | ---: | ---: | ---: |
| 0.128 以前各模式已合并 | 24 | 37 | 0 | 13 |
| 新模式独立 | 13 | 26 | 1 | 34 |
| 与旧模式合并，冲突留为未知 | 24 | 38 | 0 | 12 |

新增一致 2 对，原有 1 对退回未知。[Branching1](https://github.com/secure-software-engineering/PointerBench/blob/4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01/src/basic/Branching1.java) 的标签把两条分支都列为可能路径，但整数固定为零，只有小于零才会把两个引用指向同一对象。保留原标签，按不一致计。另有 3 对在正常执行中没有到达选区，仍全部计为未判。不能把非到达或冲突转成负例。

执行 `python -m evaluation.quality.completion_heap_study` 可复算[归档结果](results/completion_heap/checks.json)。原始关系数按标签计，实际复核负担还需明确队列如何处理未知。
