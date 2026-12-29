# 在指定数据模型间比较 C 和 C++ 整数值

MITRE CWE 5.1 的 [#1102](https://cwe.mitre.org/data/definitions/1102.html) 描述代码依赖于可能随机器变化的底层表示。目录将其标为语言无关、Base、Incomplete。这里缩小到手写的 C11、C++17 标量存储大小与整数运算。比较的是**同一表达式在指定模型下返回的数值**。数值改变只说明对这些模型敏感。是否有意依赖该表示、是否需要跨模型保持相同以及程序是否有误，均需额外依据。选定模型间同值也不能保证在所有机器上同值。

## 明确模型

`jstring.data_models.describe(flow, file, node, unit, contract=DataModelContract(file, node, models))` 选择完整的返回表达式。契约中的 `models` 是含两到三个互不重复名称的有序元组。缺契约、缺少模型、重复、未知名称、错误文件或过期节点均保留未知。没有默认宿主模型。

模型名称在本协议中特指下表的**完整约束**。每字节 8 位，标准整数无填充位。数字列单位为字节。按 [Oracle ILP32 与 LP64 对照](https://docs.oracle.com/cd/E19620-01/805-3024/lp64-1/index.html) 和 [Microsoft LLP64 说明](https://learn.microsoft.com/en-us/windows/win32/winprog64/abstract-data-models) 选取常见宽度。表中额外固定了 `size_t` 的底层类型等条件，不能只凭平台名字推断全部属性。

| 名称 | char | short | int | long | long long | void * | size_t | size_t 底层类型 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| ILP32 | 1 | 2 | 4 | 4 | 8 | 4 | 4 | unsigned int |
| LP64 | 1 | 2 | 4 | 8 | 8 | 8 | 8 | unsigned long |
| LLP64 | 1 | 2 | 4 | 4 | 8 | 8 | 8 | unsigned long long |

依据 [C11 委员会草案 N1570 §6.5.3.4、§6.5.5](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf) 和 [C++17 草案 N4659 §8.3.3](https://www.ece.uvic.ca/~frodo/cppdraft/n4659/html/expr.sizeof)，`sizeof` 以字节为单位，结果具有无符号的大小类型。以 `sizeof(sizeof(long))` 为例，外层使用的是结果类型的存储大小，三项值为 4、8、8。内层表达式无需求值。`sizeof(long) - sizeof(long)` 的两个叶子可能都变化，整式在三个模型下始终为 0。

## 支持范围和证据

- 一份无外部宏的独立源文件，只有 `int name(void) { return 表达式; }`。排除预处理、行拼接、三字符组、额外声明、变量和不完整的局部选择。仅凭调用者提供的完整、合式教学片段，未做编译有效性判定。
- 至少包含一个支持的 `sizeof`。类型限表中的基本整数常规拼写及其对应有符号或无符号类型，另允许 `void *` 类型和 `sizeof(sizeof(受支持类型))`。不处理指针值、数组、结构布局、对齐、浮点类型、宽字符或自定义别名。
- 允许规范无后缀的非负十进制 `int` 常量、分组、加减乘、整除、余数和最外层的一次比较。操作数、每一中间值和最终值都必须位于 0 至 2147483647。这个共同区间可由三个模型的 `int` 和 `size_t` 精确表示，不必模拟溢出、回绕或目标相关的有符号转换。非负整除向下取整。C++ 比较结果按函数的 `int` 返回类型表示为 0 或 1。
- 任一请求模型超出该范围、除数为零、信息不足或预算耗尽，整组为 `unknown`，不返回部分结果。拒绝范围包含部分语言本身有定义的写法。换为更窄的模型集合属于独立契约。
- 成功时 `comparison` 为 `same-value` 或 `different-value`。有序的 `values` 给出模型和十进制字符串 `value`。原始数值只出现在 `values[].value`。`evidence` 标记每个计量项的 UTF-8 字节区间和存储类别，双层 `sizeof` 只记录外层。
- 文件上限 16384 字节、2048 个语法节点。选择上限 1024 字节、256 个语法节点。递归深度至多 16，最多 16 个计量项。单次遍历同时计算至多三个值，工作量随表达式规模线性增长。未使用宿主机器的类型布局。

## 冻结对照和首次观测

[独立生成器与评分](data_models.py) 先写出各模型的手算三元组，再投影到全组和三对有序模型。个别列无值时，只有不含该列的子集可以判定。冻结字符、字节位置、契约、标签和程序后先记录原 `value` 结果，再添加计量模块。未执行、导入或编译任何样例。

| 预登记模型集合 | 不同值 | 同值 | 未知 | 全部数值与分类匹配 |
|---|---:|---:|---:|---:|
| ILP32、LP64、LLP64 | 38 | 24 | 68 | 130 / 130 |
| ILP32、LLP64 | 18 | 48 | 64 | 130 / 130 |
| LLP64、LP64 | 32 | 32 | 66 | 130 / 130 |
| LP64、ILP32 | 32 | 32 | 66 | 130 / 130 |

主分母为首行的 130 个位置，C 和 C++ 各 65 个，两种语法共享题型。每种语法得到 19 个不同值、12 个同值和 34 个未知。后面三行重复使用相同位置。无契约的 130 次保护检查全部为未知。按协议保留所有 68 个三模型未知项，含 8 个仅部分模型可比较的位置。不能把保护项匹配当成数值求解成功。

原 `value` 在 128 个位置未知，另外两个只含普通算术，均不在本查询的计量范围内。首测与复测的原查询摘要一致。Linux 同机两轮在已有解析树上新增 520 次显式比较累计 20.56、19.52 毫秒。测量不包含公共集成与额外稳定性检查，不代表其他语料的耗时。

- 输入与模型集合摘要为 `eadc09e8267dde49b79fb5ff5351c0c2f3d88ccbecbe43b001a542b70d1b8594`。
- 含标签的规范化摘要为 `9fd2113cc3ad3550320a3c88308c2ce21cc18a7ca0ded46b771a2a2c8b670754`。
- 原逐位置查询摘要组成的列表摘要为 `a97745142d3c18664011e0d38718191df42a2da492b72fcb29fa7a2572d7d810`。

在已安装依赖的独立环境中复现，使用尚未创建的输出文件。

```sh
python -B -m evaluation.quality.data_models --mode freeze --cases models.json
python -B -m evaluation.quality.data_models --mode baseline --cases models.json --out original.json
python -B -m evaluation.quality.data_models --mode measure --cases models.json --out measured.json
python -B -m unittest discover -s tests -p 'test_data_models.py' -v
```
