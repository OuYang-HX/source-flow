# 按字段追踪输出的组成

用 `argument_dependency` 的 `"storage":"fields"` 可追问静态字段或字符串键。以下是绘画练习中的两个不同读点。

```python
def sketch(x, y):
    pen = {"tint": x, "edge": y}
    saved = pen["tint"]
    other = pen
    other["tint"] = y
    present(saved, pen["tint"])
```

选中整个调用并传入 `{"entry":"sketch","storage":"fields","inputMask":1,"outputMask":3}`。两个实参的依赖分别为 1 和 2。第二个读点可通过 `allocation`、`receiver`、`member` 和边上的 `definition` 回到分配、接收者绑定、键和最后一次写入。在证据里只记录位置，避免写入键的原文。可以与 `selection: return` 组合使用。

复用[按需前缀回放](cell_flow.md)的局部绑定、别名、指令顺序和上限。只接受普通标量、局部新建、静态键和有写入证据的读取。支持 Python 字典、Go 字符串到原语的映射、JavaScript/TypeScript/TSX/ArkTS 的自有数据属性，以及 Java 同文件的简单顶层类。Java 只处理无继承、无显式构造或初始化逻辑的实例字段。遇到未知键、读前可能逃逸、条件写入、原型访问、动态属性、隐藏副作用等保留复核。不会根据缺失的成员猜一个默认值。

## 两项独立课堂条件

[人工标注](field_reads_cases.md)把仅用于个人练习的颜色指定为 x，分别约定纠错时直接生成的诊断条（CWE-210）和调试展示（CWE-215）。这项实验只验证给定角色和位置的结构依赖，不判断信息实际敏感性或谁有权看到输出。

每个任务在七种语法上各 84 项，校准和留出各 42 项，分别 14 正、14 负、14 保护。共定位 224 处，其中 168 处指定调用全部到达，其余 56 处没有标注。112 个常规答案的位置和所有输入位匹配，56 个保护项均为未知，待看 168 → 112，误留负例 56 → 0，正例丢失 0。

Linux 单轮定位 69.6 ms，审查 174.3 ms，普通和筛选页面生成 5.6 和 32.4 ms，含空页字节数 112,670 → 105,046。用 `python -m evaluation.quality.field_reads_study` 复核[归档](results/field_reads/checks.json)。
