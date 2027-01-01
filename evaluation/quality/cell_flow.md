# 按读取时刻追踪数组元素

在 [argument_dependency](entry_slots.md) 增加 `"storage":"indexed"`。适用于整个调用或 [单个返回语句](if_classroom.md)。例如

```python
def sketch(x, y):
    pad = [x, 0]
    saved = pad[0]
    other = pad
    other[0] = y
    exhibit(saved, pad[0])
```

选中 `exhibit(saved, pad[0])`，声明 `{"entry":"sketch","inputMask":1,"outputMask":3,"storage":"indexed"}`。两个输出的依赖依次是 1 和 2。第一个读取发生在覆盖前，第二个读取使用别名写入的 y。若只关心展示的第二项，改成 `"outputMask":2` 即可。

只在倒查碰到访问时回放同一过程内通向该读取的直线前缀。绑定槽区分同名局部变量，赋值保留共享对象，每个位置只记录最后写入的表达式和位置，沿原有图在该表达式所在处继续追踪。图节点给出分配、接收者绑定、下标和写入证据。查询结束后释放状态。单位过程和节点预算不变，前缀最多建立 16 个对象，每个最多 64 个显式元素。条件写入、越界、动态位置、可能逃逸、调用副作用、预算耗尽等均不据此排除。依赖普通标量和无隐藏修改的假设，不建模异常或执行可达性。

本组涵盖 Java 一维数组、Python 列表、JavaScript、TypeScript、TSX 和 ArkTS 的无空洞数组。Java 新分配的数组还可以追踪长度表达式，已知长度且在界内的未写位置按默认初始化处理。可参阅 [JLS 第 10 章](https://docs.oracle.com/javase/specs/jls/se21/html/jls-10.html)、[Python 列表](https://docs.python.org/3/tutorial/introduction.html#lists)和 [JavaScript 数组](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array)。

## 画板擦除实验

以 CWE-212 对应的移除条件为例，个人练习色由题面指定。只问展示值是否保留该输入的结构路径。没有推断实际信息的敏感性、接收者权限或完整的清理策略。

[题面和人工依据](cell_flow_cases.md)与位置、计分、选择器在运行前固定。84 处候选命中全部 72 处指定调用，12 处无标注。校准和留出各 36 题，各有 12 正、12 负、12 保护。常规 48 项依赖位和位置全对，24 项保护均保留，正例丢失 0，误留负例 24 → 0，待看 72 → 48。Linux 单轮定位 58.1 ms，审查 88.9 ms，普通与筛选页面生成 2.4 和 26.9 ms。含空页字节数 48,380 → 45,069。可用 `python -m evaluation.quality.cell_flow_study` 离线复核[原始结果](results/cell_flow/checks.json)。
