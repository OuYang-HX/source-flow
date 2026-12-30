# 显式抛出在当前函数内经过哪些处理与清理

## 实现前登记

给定完整的 Java `throw_statement` 或 Python `raise_statement`，只回答当前函数内能确定的路线。以源程序有效、所支持普通语句和构造正常求值为前提。无调用栈上层的处理结论，不推断隐式异常、外部调用或系统状态。所有输入为自写的图块展示语法练习。只作文本和 Tree-sitter 语法解析，不加载、编译、执行样例。

[Java 语言规范 §14.18](https://docs.oracle.com/javase/specs/jls/se25/html/jls-14.html#jls-14.18) 定义显式抛出与空值的特殊处理。[§14.20](https://docs.oracle.com/javase/specs/jls/se25/html/jls-14.html#jls-14.20) 给出首个匹配的处理器、清理后继续及覆盖规则。只在可排除同名声明时采用 [java.lang 异常类型树](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/lang/package-tree.html) 的有限子集。

Python 以 [3.12 的 raise 语义](https://docs.python.org/3.12/reference/simple_stmts.html#the-raise-statement)、[try 语义](https://docs.python.org/3.12/reference/compound_stmts.html#the-try-statement) 及[内建异常层级与上下文](https://docs.python.org/3.12/library/exceptions.html#exception-hierarchy)为模型。明确采用稳定的标准内建名称这一运行时假设。捕获处理期间的裸抛出沿用当前活动异常，清理期间仍挂起的异常也保留原身份。没有可证明的本地活动异常时未决。处理体和 `else` 内新抛出的异常绕过同一组处理器。覆盖后离开函数的异常可与原异常同类型，不据类型认定为同一对象。

[独立生成器](exception_routes.py)按表组合 6 个内层匹配或处理结果、4 个清理结果及 2 个外层处理模式。每种语言各 48 个组合，外加直接抛出、选中处理或清理体内的抛出、多类型捕获、上级类型、恢复活动异常和各语言特有边界。源位置由标注的语句首字节扩展到完整语法节点。真值表使用原抛出位置区分异常身份，不依赖分析器给出的路线。

| 语言 | 原异常离开 | 其他异常离开 | 显式返回 | 到达函数末尾 | 未决保护 | 总数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Java | 16 | 20 | 17 | 9 | 10 | 72 |
| Python | 19 | 20 | 17 | 9 | 12 | 77 |
| 合计 | 35 | 40 | 34 | 18 | 22 | 149 |

各语言另有一条 4 步编辑历史，只改捕获类型，使匹配变为未匹配、未决，再恢复。要求 6 次更新各自等于冷建，8 个历史答案重查不变。独立分母不含这些版本。输入与真值按排序紧凑 JSON 计算的 SHA-256 为 `cbd5702b20549860a97667f8151cbee0c25ae6fc5d9a446fe49a37592074c272`。旧版引擎摘要为 `fa453ddea15db7eacdaf96df4e79ebc1a48188e529017a5105bca51a29480e6f`。

## 契约和评分

候选的 `kind` 为 `exception-route`，`scope` 为 `current-function`。接入前调用 `describe(flow,file,node,unit)`，接入后使用 `Inspector.at(...,facts="exception_routes")`。选区和每个执行步骤使用原始文件、行、UTF-8 半开字节位置。

- `selectedStep` 是选中抛出在完整步骤序列中的零起始序号。`selectedException` 及 `outgoingException` 记录限定类型和原抛出位置。重新抛出沿用原位置。
- `completion` 取 `throw`、`return`、`fallthrough` 或 `unknown`。`selectedEscapes` 检查原对象，`exitsExceptionally` 检查最终是否传播任何异常。前者为假时后者仍可为真。
- `steps` 按进入顺序列出抛出、重抛、实际命中的处理器、清理、`else`、简单局部写入与返回。处理体效果分为处理完成、原对象重抛和改抛其他异常。清理记录进入时的挂起状态及清理体自身的完成方式，区分恢复、抑制、覆盖、原异常重抛和产生新转移。
- 精确命中要求步骤顺序、位置、事件、身份及所有出口字段相符。所有完整结果必须记录前提。未知时清空步骤、对象和两个布尔结论，有原因且不得给出确定出口。未决、过度结论、异常、错位、重复不稳定和各类答案差异分开计数。

旧版只在同一位置记录 `control` 与 `ir` 是否完整。图覆盖度不折算为异常类型匹配或精确路线。每次重复同点查询，逆序仅交换独立输入顺序。计时包含建立或更新快照和取得事实，不含评分。

```sh
python -B -m evaluation.quality.exception_routes freeze --out inventory.json
python -B -m evaluation.quality.exception_routes baseline --out baseline.json
python -B -m evaluation.quality.exception_routes candidate --out candidate.json
python -B -m evaluation.quality.exception_routes candidate --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_exception_routes.py
```

`baseline` 仅在上述固定的原版引擎副本中运行。每次写入新的结果路径。

## 复核记录

上段为预登记原文。评估脚本 SHA-256 为 `0cb3d587f53aefd702ddec52f4d81f643fc0e11420498a6db6032cd83a63b03d`。本次在固定基线上只添加 [独立分析模块](../../jstring/exception_routes.py)，测量登记前的模块入口。

| 语言 | 旧 control 图完整 | 旧 ir 图完整 | 新查询精确匹配 | 保护项未决 |
| --- | ---: | ---: | ---: | ---: |
| Java | 6/72 | 70/72 | 62/62 | 10/10 |
| Python | 7/77 | 74/77 | 65/65 | 12/12 |

原查询仍可用于导航。扩展图会保留可能的捕获及向外传播边，无法由图完整性直接判断首个匹配类型、处理后的异常身份或清理覆盖。新查询的 127 条精确结果全部通过步骤和出口核验。原异常越过函数边界 35 条，换成另一个异常 40 条，正常返回 34 条，到达函数末尾 18 条。没有遗漏或保护越界。编辑组 6 个已知、2 个未决符合预期。原版和候选各 6 次更新均与冷建相同，8 个历史版本回查不变。

| 测量 | 引擎摘要 | 按键排序后的响应摘要 |
| --- | --- | --- |
| 旧版 | 见预登记 | `54445d9ea58d7e30a6f0811c5bb7ef3eb50ff30fc8bbd6de92d22ecfd5c6c406` |
| 首次 | `427f6d83d1c97f87778ff1a17e0c52c95cfddd09089657b6313711eb6a6a9b40` | `bf034c4c6117b5f542f2ac44128968eb190187f9a6e91bc4b4bfd4dbaab37594` |
| 复核 | `81ed9796cad441f8cb6468f0f54a3899185021a61bdbacc752771c334ecf8c42` | `4f351537961d405a969fdd2a0f335694ee646bb5eaa1665075cc01783ca33792` |

复核版正逆序逐字段相同。与首次相比，62 个独立 Java 完整答案及 3 个 Java 历史完整答案增加了类型、导入上下文齐备的明确前提，其他字段相同。Linux 单核正序 149 次建快照并首查合计 88.596 毫秒，同点复查合计 8.425 毫秒。逆序分别为 90.341 和 8.814 毫秒。数据仅适用于这些小型课堂片段。

### 独立边界

首次以 Python 3.12 为模型，未识别较新解析器可接受的 [Python 3.14 无括号多类型捕获](https://docs.python.org/3.14/reference/compound_stmts.html#except-clause)。该形式具有多个类型子项，只检查第一项会漏配。复核版拒绝超出模型的拼写，也拒绝可能遮蔽内建异常名的函数泛型参数。显式返回尚未改写的已捕获对象按普通值返回，不算异常传播。额外测试曾有一条多行样例带入多余字符导致语法解析失败，修正该测试文本后 [12 项单测](../../tests/test_exception_routes.py) 均通过。原输入和标签没有更改。

### 范围及上限

只检查普通 Java 方法或顶层 Python 函数。Java 要求源快照中的类型和导入上下文齐备，借助已有索引排除局部声明、同名类及导入歧义。Python 复用词法绑定扫描，排除局部、模块和动态环境的不确定性，同时声明标准内建与模块名称稳定的运行时假设。对捕获名、裸重抛和新建实例分开记录。返回结果中的原身份只回答异常传播，与普通对象作为返回值离开无关。Python 异常上下文和因果链不在输出范围。

支持有限内建层级、单个直接构造、Java 空值抛出、Java 多类型捕获和 Python 普通元组捕获。进入处理器前按顺序匹配，先命中后不再测试同级其他处理器。清理体可能正常恢复挂起状态，以返回抑制异常，或覆盖成另一个异常。没有局部活动异常证据的裸抛出、调用结果、动态类型、未知条件、未支持的语句或隐式效果、资源管理、异常组、不可达选区均保持未决。不会把本函数异常退出外推为无人处理。

单文件上限为 8192 个节点和 262144 字节，方法为 2048 个节点。路线推导嵌套上限 16，工作计数 8192，输出事件 96。每个保护区最多 16 条处理器，每条最多 8 个类型。快照缓存上限为 64 个函数及累计 2048 个事件与选区计费单位。同一函数的不同抛出点共享内部轨迹，返回独立副本。缓存计数与旧快照隔离已独立验证。
