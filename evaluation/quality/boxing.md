# Java 隐式装箱和拆箱位置

[目录 #1235](https://cwe.mitre.org/data/definitions/1235.html) 涉及性能关键操作中的包装类型。这里计量一个指定方法内写出的**隐式转换位置**。方法是否性能关键、允许多少个转换位置须由调用者提供。即使超过约定，也没有测量运行次数、对象分配、缓存行为、耗时或程序质量损失。

## 查询口径

`jstring.boxing.describe(flow, file, node, unit)` 选择完整的 `method_declaration`。返回 `count`、`boxing`、`unboxing`、方法区间和按 UTF-8 字节区间排序的 `evidence`。各项标出方向、上下文、行和区间。例如两个 `Integer` 相加并返回 `Integer`，两个操作数各有一个拆箱位置，和式还有一个装箱位置。嵌套区间可以重叠。

传入 `contract=BoxingContract(file, node, maximum)` 表示已指定该方法为性能关键区域，并给出位置数的含等上限。上限限于 0 到 2 的 53 次方减一之间的整数。恰好等于上限为 `within-limit`，超出为 `over-limit`。不传契约便没有 `comparison`。未支持的语义、错误快照、错位或无效契约均返回 `complete=false`，没有部分数值或位置，带契约时比较为 `unknown`。结果不含源码、标识符或阈值。

该模型以封闭、合式的 Java 21 教学单元和标准 `java.lang` 类型为前提。以 [JLS §5.1.7–8](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.7) 的八对基本类型与包装类型为基础，按 [赋值上下文](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.2) 和 [返回语句](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.17) 的要求判断初始化、赋值与返回。支持装箱后转为 `Object` 和拆箱后基本类型拓宽。仅发生拓宽或引用复制时计零。

[数值提升](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.6)、[相等运算](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.21) 和 [条件与](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.23) 分开处理。两个同类包装引用以 `==` 比较时没有拆箱。一个操作数是相应基本类型时，比较可能要求拆箱。短路跳过的右操作数仍有静态位置。包装引用可能为空也不改变静态类型。查询不证明表达式正常完成。

## 有界范围

- 只支持一个无导入、无显式继承、无泛型的普通顶层类和一个直接方法。用现有 [Bindings](../../jstring/bindings.py) 解析形参和局部声明的身份。仅接收简单名称、明确声明类型、单个已初始化局部、简单赋值和末尾返回。
- 表达式支持已绑定的名称、非负十进制 `int` 和 `long` 字面量、布尔值、空值、括号、加减乘、关系比较、相等比较和条件与或。数组、控制流、常量窄化后装箱、复合赋值、调用、强制转换、推断类型、同名包装类和多文件输入保留未知。
- 最多 32768 字节、4096 个语法节点、16 个形参、128 条语句、16 层表达式递归和 64 个证据位置。沿受支持表达式遍历一次，最后对最多 64 个位置排序。预算耗尽时整体保留未知。

## 独立预登记

[生成器](boxing.py) 在解析前用嵌套标记圈出装箱与拆箱区间，去掉标记后冻结源码、方法区间、期望方向与字节位置、阈值和未知控制。之后保存原始符号绑定快照，最后才加入计量实现。未运行、编译或导入任何教学输入。

| 分组 | 方法数 | 全部位置与方向一致或正确保留未知 |
|---|---:|---:|
| 至少一处转换 | 66 | 66 |
| 零处转换 | 39 | 39 |
| 未知控制 | 21 | 21 |

共 126 个方法，其中 105 个可判定。110 个装箱位置和 53 个拆箱位置均符合预登记，其中 64 个装箱位置来自一个预算边界方法。318 次派生比较包含 66 次过限、210 次限内和 42 次未知，均符合预期。位置数、方法数和比较数分别报告。模板共享，不外推到其他代码。

旧版绑定结果在 126 个位置均完整，只用于核对复用基础。两轮计量前后每个位置的绑定摘要相同。Linux 同机两轮在已有绑定上测得 126 次计量累计 8.77、9.81 毫秒，318 次带契约重新计量累计 17.41、20.45 毫秒。只反映该分析器的教学微测。

- 输入与上限摘要为 `678c81c17402575eb2b84e4d35c07633af9e8e8a5aac377c683cf77ab0e52404`。
- 含标签的规范化摘要为 `50c43447df39212cabcd23c16f4c9c22ea023491876b88a00dbc3c6de5edbb1f`。
- 逐方法绑定摘要组成的列表摘要为 `25d2795efc1ed646ca357eaea3cc104a31c02e825303be69f3d9ea9e11fae237`。

在已安装依赖的独立环境复现，使用尚未创建的输出文件。

```sh
python -B -m evaluation.quality.boxing --mode freeze --cases boxes.json
python -B -m evaluation.quality.boxing --mode baseline --cases boxes.json --out original.json
python -B -m evaluation.quality.boxing --mode measure --cases boxes.json --out measured.json
python -B -m unittest discover -s tests -p 'test_boxing.py' -v
```
