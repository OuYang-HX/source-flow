# 局部真值的绑定守护集

## 冻结问题

从选定的完整表达式开始求值，并对结果取真值。只问该位置的局部绑定、求值是否正常及方向，不把到达外围分支或发生实际调用作为前提证明。函数形参按已经进入普通函数处理。未到达外围分支的一组仍保留相同绑定约束。对函数字面量只考虑对象创建，不求函数体的返回值。

本组独立于[上一次 599 个位置](truth_oracle.md)，沿用其中的语法包、位置校验及 `project` 判分。仅用手写教学文本和绑定见证。选择赋值右侧或声明初始值的完整语法节点，并核对 UTF-8 半开范围、父字段和原始字节。输入不编译、不导入、不执行。未读取被测实现或预测来制作标签。

## 语义域

采用普通稳定的内建值和标准原型。没有自定义真值、下标、比较钩子、代理、动态代码或其他并发写入，忽略资源耗尽。参与选择的普通值只通过真值或稳定的内建容器操作观察。控制参数与数据参数可以独立取值。各种语法均只在各自指定的有限教学域解释。

- Python 依据[名字解析与局部绑定](https://docs.python.org/3/reference/executionmodel.html#resolution-of-names)、[删除名称](https://docs.python.org/3/reference/simple_stmts.html#the-del-statement)及[表达式求值](https://docs.python.org/3/reference/expressions.html)。函数内后续赋值可使同名读取成为未初始化的局部读取。删除移除绑定，重新赋值后再按新值观察。可变位置参数收集为元组，空元组有明确假值。
- JavaScript 依据 [ECMAScript 环境记录](https://tc39.es/ecma262/multipage/executable-code-and-execution-contexts.html#sec-declarative-environment-records)、[词法与变量声明](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-declarations-and-the-variable-statement)、[函数实例化](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-functiondeclarationinstantiation)和[普通属性删除](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-ordinarydelete)。形参缺值仍有绑定，剩余参数收集为数组。区分变量提升、词法声明初始化前的不可读状态和声明后的空值。删除只发生在局部新建普通对象的可配置自有属性上，题中没有同名继承属性。
- TypeScript 和 TSX 使用相同的现代 ECMAScript 运行时语义，不含 JSX，不假定通过类型检查或降级转译。所有被选表达式均无写入和外部调用。选区外的声明、赋值与删除仅用于指定局部状态。

## 手算模型

每种语言将 13 个作用域与 12 个真值问题配对，另有 21 个容器、成员、空集合、下标、分支与异常控制。先给出读取可能取得的全部见证，再按手工列出的表映射到最终结果。`T`、`F` 代表正常且为真、为假，`!` 代表异常。未求值的读取可以避开异常。需要先构造整个容器的情况先处理全部实际求值的成员。固定索引越界在 Python 和 JavaScript 中的处理分开标记。

| 每个表达式的结果集合 | 组别 | 合格的证据 |
|---|---|---|
| 仅 T 或仅 F | `closed` | 所有实际需要的读取都有保证且全部求值正常。方向正确、没有任何假设才计 `unconditional`。 |
| T 和 ! 或 F 和 ! | `normal` | 至少一个正常见证，另有异常见证。只有方向正确并明确列出 `normal evaluation` 才有条件性依据。 |
| 同时有 T 和 F | `mixed` | 存在相反的正常见证，只能回答未知。 |
| 只有 ! | `abrupt` | 正常域为空，只能回答未知，任何假设都不能使之成为恒定方向。 |

自由名称另列。原快照没有绑定且默认环境也未提供时，实际读取会失败。局部问题还允许外部提供普通值的假设环境，故分别记录可读真、可读假、无绑定的结果。`freeAbsent` 按脚本或函数、无绑定时的结果及原组别列出。不能把允许外部提供绑定的假设解释成原脚本必然正常。确定不可读的局部绑定无法由外部同名值替代。只有被跳过或推迟求值的读取才能忽略这一处读取的失败。

## 原始分母

| 语言 | 无条件真 | 无条件假 | 条件真 | 条件假 | 双向 | 必经异常 | 总计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Python | 49 | 36 | 18 | 18 | 21 | 35 | 177 |
| JavaScript | 59 | 51 | 12 | 12 | 16 | 27 | 177 |
| TypeScript | 59 | 51 | 12 | 12 | 16 | 27 | 177 |
| TSX | 59 | 51 | 12 | 12 | 16 | 27 | 177 |
| 合计 | 226 | 189 | 54 | 54 | 69 | 116 | 708 |

自由名称共 96 个位置。脚本和函数各 48 个，每组分别有 12 个闭合、24 个仅正常时可定方向、8 个双向、4 个必经异常。两组各有 36 个位置在不提供名称的默认环境下失败。它们包含在总分母中，不另加。

708 个查询按语言、文件、源码与区间区分。完整源码字节去重为 354 种，所选表达式字节去重为 74 种。与此前 599 项的源码和表达式原字节交集均为空。多语言共享模板，不视作同等数量的独立统计样本。

## 独立判分与复现

[评测器](truth_bindings.py)只在显式 `predict` 阶段加载分析库。仅向每个新的单文件 `Inspector` 传文件与源码，按固定位置调用 `at(file, start, end, facts="truth")`。冻结全部应答后独立配对。保留[原协议的完整格式和判分规则](truth_oracle.md#查询与判分)，包括内外坐标、`complete`、`verdict`、`reasons` 和 `assumptions` 的一致性要求。

只在 `normal` 组将仅有显式正常求值假设的正确方向记为 `conditional`。其他附加假设单列 `extra-assumptions`，不能算作无条件证明。缺少必要假设、方向相反、错误恒定化、未知、协议错误分别保留。`mixed` 及 `abrupt` 组须返回有原因的未知。`groups`、`languages`、`scopes`、`families` 与 `freeAbsent` 是同一批位置的不同切分。

| 冻结项 | SHA-256 |
|---|---|
| 输入 JSON | `e9eb9aa0cccd7a4c0ee64d0f371007e831446497ec6517eb53d511469a99ab22` |
| 标签 JSON | `6d5159ae2e2423642fcf21ac1f8fb79578e7375d0ac1682da4627c737bcbd733` |
| 评测程序 | `ecebf553d77df44704f1536f54a24a65313362b7c6243fcbebf39beb9f0ac1b4` |
| 复用的原评分模块 | `13283b5413babe75c0135ebb6e7450a716b85a60d78d1448212a713f4141538c` |

本轮仅冻结和执行[模拟协议测试](../../tests/test_quality_truth_bindings.py)。使用空输出目录，文件禁止覆盖。

```sh
python -B -m evaluation.quality.truth_bindings freeze --inputs "$out/inputs.json" --labels "$out/labels.json"
python -B -m unittest -q tests.test_quality_truth_bindings
```

后续预测单独调用 `predict --inputs ... --predictions ...`。锁定输出后用 `score --inputs ... --labels ... --predictions ... --out ...`。没有据此报告实际引擎结果。
