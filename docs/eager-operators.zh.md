# 实参中的算术和位运算

`argument_sources` 回答一处读取或完整实参由哪些源码位置构成。`operators="eager"` 允许在原先的加法以外，继续追溯两侧都参与求值的原始标量运算。调用者须确认运算没有自定义重载、访问器或间接写入。保留原有局部、辅助函数和直接调用者三种范围。

```python
from jstring import Inspector, Request

src = """def mark(z): return z
def plot(x,y): return mark((x-y)*2)
def top(a): return plot(a,1)
def side(b): return plot(2,b)
"""
token = b"(x-y)*2"
lo = src.encode().index(token)
query = Request("art.py", lo, lo+len(token), "argument_sources", {
    "boundary": "snapshot", "selection": "argument",
    "returns": "expressions", "operators": "eager"
})
reply = Inspector({"art.py": src}).decide(query)
graph = reply.answer["facts"]["argument_sources"]
assert graph["comparison"] == "parameter-component"
```

第一条调用里的 `x` 有开放形参参与，第二条调用里是 `y`。如果分别收集两侧来源再随意搭配，会虚构 `plot(2,1)`。这里保留一次调用中的实参组合。加上 `def bottom(): return plot(2,1)` 才会得到 `mixed`。不同局部条件的可行性没有一起求解。

- 支持 Java、Python、JavaScript、TypeScript、TSX、ArkTS、C、C++、Go、Rust 的既有普通调用子集。识别各自语法允许的 `+ - * / % << >> & | ^`，以及部分语言中的 `>>>`、Go 的 `&^`、Python 的 `//`。一元形式接受适用的正负号和按位取反。
- 查询辅助函数时，返回式中没用到的参数仍检查是否有不支持的调用或写入，数据叶子只记录实际经过返回式的操作数。快照回查共享[已有图预算](caller-components.zh.md)。图内 `unary`、`binary` 节点给出运算符与子边。求解超限或遇到不支持的绑定时不发布半张图。
- 这里既不证明运算不会溢出或失败，也不进行数值消除。例如 `x - x` 保留 `x` 的来源。结构上来自形参无法证明结果受它影响。短路、对象方法或动态操作应当单独复核。

用 `review --facts argument_sources --contract '{"boundary":"snapshot","returns":"expressions","selection":"argument","operators":"eager"}'` 接已有的完整实参捕获。其他参数见[PR 指南](pr-guide.zh.md)。
