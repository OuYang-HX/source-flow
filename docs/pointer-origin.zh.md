# 两个位置来自同一个数组吗

绘图代码里，两条色带的内容可以完全一样。要判断两个游标是否仍在同一条色带上，需要分别追踪每个游标绑定到哪个数组、偏移了几格，以及哪些分支可以到达观察点。

```c
void draw(int flip) {
    int warm[3] = {1,2,3};
    int cool[3] = {1,2,3};
    int *begin = warm;
    int *end = begin + 3;
    if (flip) { end = cool + 3; }
    emit(begin, end);
}
```

对于命中整个 `emit(begin, end)` 的规则，用 `review --plan` 声明以下问题。键名 `strip-pair` 对应你自己的规则 ID。

```json
{
  "strip-pair": [
    {"match": true, "fact": "pointer_origin", "queue": "pointer-origin",
     "contract": {"selection":"pair", "originArgument":0, "argument":1,
                  "inputs":"zero", "expect":"same-array"}}
  ]
}
```

`flip` 为零时两个位置都在 `warm` 上，相差 3 格。非零时终点在 `cool` 上。结果 `reachedRows=[0,1]`、`separateRows=[1]`、`differences=[3,null]`，摘要会指出第 1 行是需要复核的输入组合。`null` 表示两个来源不同，没有求差。把非零分支改成 `return;`，则只有第 0 行到达。

| 想回答的问题 | 命中范围 | contract |
| --- | --- | --- |
| 两个位置是否在同一个数组 | 整个调用 | 见上例 |
| 两个位置是否同源且下标相等 | 整个调用 | 将上例的 `expect` 改为 `same-position` |
| 作为实参的减法是否满足同源前提 | `emit(end - begin)` | `{"selection":"difference","argument":0,"inputs":"zero"}` |
| 直接选中减法 | 上一行里的 `end - begin`，作为唯一实参 | `{"selection":"expression","inputs":"zero"}` |

`pair` 按 `argument` 减 `originArgument` 的顺序记录元素间距。`positions` 每个组合包含两个 `[数组编号,元素偏移]`。先按数组声明顺序编号，再逐步应用偏移和重绑。位置相同只表示同一数组内的同一偏移，不比较物理地址。`comparison=present` 表示至少一个到达组合不满足要求。`absent` 需要每个到达组合都满足要求，队列还会在两版分别重放证据。

## 范围

- 只读 C 和 C++ 源码。当前支持简单过程中的定长 `int` 数组、直接指针复制、取下标地址、加减整数偏移和字面量整数的加减乘。常量数组下标写入须严格在数组内。指针可以指向尾后位置。包括中间步骤在内，每次移动都单独检查。语义依据见 [C11 草案 6.5.6](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=111) 和 [C++ 草案 expr.add](https://eel.is/c%2B%2Bdraft/expr.add)。
- `inputs` 为 `zero` 时按整数参数是否为零分组，`booleans` 时按布尔形参真假分组。第一形参占最低位。支持带块的分支、提前返回、同一参数的重复判断。最多四个参数、十六个判断、单数组 64 格、所有数组合计 128 格。
- 不解析宏、指针强转、动态分配或未知调用的写入。缺少可达组合、超出边界、超出预算、不能确认的位置都保留复核。`object_sharing` 仍使用既有规则。
- [冻结教学观测](../evaluation/quality/strip_origins.md) 只验证 [CWE-469](https://cwe.mitre.org/data/definitions/469.html) 的同源前提，不推断减法用途或后续行为。
