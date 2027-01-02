# 同一次调用中是否有重复键

选择整个调用，使用 `argument_uniqueness`。它同时对齐每个输入下实际到达的实参，适用于按顺序传递多组键值的接口。例如绘图接口 `ribbon(key1, color1, key2, color2, key3, color3)` 要求三个色带编号互不相同。

```java
static void paint(int x) {
    int first = x + 1;
    int second = 2 - x;
    ribbon(first, 1, second, 2, x + 2, 3);
}
```

```json
{"model":"integers","domains":[[-3,3]],"arity":6,"positions":[0,2,4]}
```

`arity` 是实参总数。`positions` 指定要比较的实参下标，从零开始。这里 7 个输入都能到达。只有 `x = 0` 时第二个和第三个键相等，因此 `collisions` 为 1。`firstCollision` 给出输入 `[0]`、下标 `[2,4]` 和共同的值 `2`。两个不同输入产生相同的键不会触发这项判断。

- `comparison` 为 `present` 表示存在一次重复，为 `absent` 表示指定输入域内每次到达都满足唯一性。未到达、超出模型或缺少证据会得到 `unknown`。
- `pairCounts` 逐对统计。同一行三个键相等时累计三对，`collisions` 仍只增加 1。`argument-uniqueness` 队列仅在两版都能重放并排除冲突时推迟该问题。
- 使用 1 至 4 个有符号整数输入的闭区间，笛卡尔积最多 256 行，2 至 8 个实参。按有符号 32 位整数检查源运算。可附加 `"receiver":"qualified"` 选择简单限定调用。`helpers` 和 `callers` 支持 `locals` 或 `snapshot`，同时启用时范围需相同。每条调用路线独立计算。

## 受条件控制的文本键

```python
def paint(day):
    first = "sun" if day else "moon"
    second = "moon" if day else "sun"
    ribbon(first, "red", second, "blue")
```

选择整个 `ribbon(...)`，契约用 `{"model":"text","inputs":"booleans","arity":4,"positions":[0,2]}`。两个键各有两种可能值，但在同一行里它们总是不同的。若把第二行赋值改成 `second = "sun"`，则仅在 `day` 为真时冲突。

所有实参都按只读文本处理。最多 8 个布尔形参，以声明顺序排列，首个为行号最低位。每行内给相等的已选文本相同编号。未到达为 `null`，没有任何到达则留队。`classes` 中的编号每行重新分配，报告不包含实际键值。按精确 Unicode 文本比较，不推断接收方的大小写或规范化规则。

十种过程语法支持普通调用。Java、Python 和 JS/TS 系列接受显式的 `"receiver":"qualified"`。Go 限于末尾调用。C、C++ 和 Rust 使用受限的只读字符串、局部绑定和条件选择。对不明写入、实参转换、输入类型不匹配或求值超限保留检视。

## 限定的 CWE-462 课堂实验

[预先固定的方案](ordered_keys_plan.md) · [题卡](ordered_keys_cards.py) · [独立枚举和执行脚本](ordered_keys_study.py) · [统计](results/ordered_keys/layer.json)

十种过程语法共 200 个指定位置。校准、留出各 40 个冲突、40 个无冲突、20 个预期未知。Linux 和 Windows 上 160 个确定判定均符合手工标签，40 个未知全部留队。ast-grep 给出 240 个候选，其中额外的 40 个未标注命中也全部保留，最后队列为 160。结论只适用于约定的有序整数键和输入域。
