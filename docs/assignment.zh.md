# 调用前是否一定赋过值

`definite_assignment` 从完整调用中选中一个局部变量实参，逐组回看可达的显式赋值、默认状态和提前返回。适用于 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、C、C++ 和 Rust。普通 `initialization` 仍可直接查询局部读取的控制流状态。

```python
def draw(x, y):
    if x == 0:
        shade = 7
    if x != 0:
        return
    emit(shade)
```

把 `emit($X)` 的完整命中交给下面的 `review --plan` 计划。

```json
{
  "drawing": {
    "fact": "definite_assignment",
    "match": true,
    "queue": "definite-assignment",
    "contract": {"argument": 0, "inputs": "zero", "expect": "written"}
  }
}
```

`inputs` 取 `zero` 时，按形参位置把零与非零分别编码成 0 和 1，首个参数占最低位。取 `booleans` 时两者分别代表假和真。`argument` 从 0 开始。

例子中 `x` 为非零的组合都已退出。剩下的两组 `[0, 2]` 都经过第 3 行写入。把第二次判断改为 `y != 0` 后，到达点变成 `[0, 1]`，其中第 1 组的 `x` 非零且 `y` 为零，遗漏了赋值。`--explain-origins` 能给出这组输入与局部绑定的位置。`reachingWrites` 与 `reachedRows` 逐项对应，记录实际生效的最后一次写入在 `events` 中的下标。未写入时为 `null`。

| `expect` | 哪些状态满足要求 |
| --- | --- |
| `written` | 已显式赋值，包括显式写入零或空指针 |
| `initialized` | 上述状态，以及 Go 的隐式零值和 ECMAScript 的 `let` 初始 `undefined` |

只要一组到达但不满足要求，`comparison` 就为 `present`。若有可达组且全部满足，结果为 `absent`，专用队列复算通过后可暂缓。缺少绑定、未建模的调用、较早的未初始化读取、超限或无可达组都保留为未知。判断仅针对所选实参的存储状态。即使指针已赋值，仍可能为空。需要区分空值时可另用[可空结果分析](optional-value.zh.md)。

当前支持一个普通过程、最多 4 个稳定输入、16 个判断、8 层分支以及 32 个单一作用域的局部变量。输入允许重复检查、组合条件和提前返回。右值支持小整数、整型形参、直接局部复制和简单原生指针取址。未解析的写入、间接修改、循环及遮蔽不作肯定判断。只读源码，不检查编译器是否接受每条路径。

[多语言显式赋值](../evaluation/quality/brush_setup.md)和[原生指针初始化](../evaluation/quality/pointer_setup.md)分别保存了冻结材料、对照结果和复算方法。
