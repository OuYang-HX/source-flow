# 局部赋值与正常求值的独立留出组

## 预登记问题

从指定表达式开始求值，考察到达该位置的局部定义及各变量之间的关系。问题包含两个层次。先判断两个读取之间的关系，再判断用同一关系选择分支时能否正常得到确定方向。目标是区分保持相关的值、更新后的值、已经失效的读取和没有正常结果的表达式。

只使用手写 Python 与 JavaScript 普通函数。假定参数已正常绑定，采用稳定内建值与标准原型，没有用户钩子、代理、外部写入或资源耗尽。选区外仅构造和更新本地状态。嵌套函数按已进入函数体观察，捕获值在创建之后不再由外围改写。不证明实际调用或外围可达。每个前缀均在四种输入下正常完成，可能的读取失败和分支异常发生在选区内。

未查看已有守护集的预测、被测实现或新预测。与此前两组冻结输入核对，完整源码和被选表达式的原始字节交集均为空。Tree-sitter 只核对整份语法及确切的赋值右侧或声明初始值范围。不编译、导入或执行教学输入。

## 独立推导

两个独立输入先按各自语言转换成布尔值。后续只观察这两个真值、复制关系和新建对象的局部状态。按 `00`、`01`、`10`、`11` 固定顺序穷举，所有同一列的读取共享同一个输入。保留关联，不能把各变量可能值独立做笛卡尔积。

1. 手工追踪每次赋值和对象别名变更，分别记录假如读取左右操作数时的四列结果。复制的标量不会随原变量重新绑定而变化。共享对象上的写入对所有仍然指向它的引用可见。重新绑定、后续写入、分支合流、同名遮蔽和捕获都按源位置处理。
2. 第二次独立推导使用四位掩码分别标记真值与异常输入。按条件掩码选择写入后的状态，对照第一步的两列读取表。只处理手写标注，不解析源文本求值。实际要求读取某个操作数时才计其异常。
3. 每组分别给出关系本身和完成选择后的结果。用手工给定的 `T`、`F`、`!` 表示真、假、异常，再复核关系运算和分支是否符合这些列。未被选中的分支不产生异常，判断本身的异常先于两个分支。
4. 26 组状态各有 Python 和 JavaScript 两种写法，每种写法固定两个观测位置。52 对共 104 个位置，逐项保留，共有 104 种完整源码、85 种被选表达式文本。位置间相关，不能当作独立重复试验。

Python 的绑定、解包和容器更新依据[赋值语句](https://docs.python.org/3/reference/simple_stmts.html#assignment-statements)和[对象身份](https://docs.python.org/3/reference/datamodel.html#objects-values-and-types)，局部读取遵循[名字解析](https://docs.python.org/3/reference/executionmodel.html#resolution-of-names)。JavaScript 依据 ECMAScript 的[环境记录](https://tc39.es/ecma262/multipage/executable-code-and-execution-contexts.html#sec-declarative-environment-records)、[词法声明](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-let-and-const-declarations)、[赋值和条件表达式](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-assignment-operators)与[普通对象操作](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-ordinary-object-internal-methods-and-internal-slots)。分别处理声明初始化前的读取、已经初始化为空值的变量和删除属性后的结果。普通原型没有题中所用的同名继承属性。

## 固定分母与评分

| 语言 | 无条件真 | 无条件假 | 条件真 | 条件假 | 双向 | 必经异常 | 总计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Python | 8 | 9 | 8 | 6 | 8 | 13 | 52 |
| JavaScript | 8 | 11 | 7 | 7 | 12 | 7 | 52 |
| 合计 | 16 | 20 | 15 | 13 | 20 | 20 | 104 |

按关系和选择两种观测再切分。关系有 23 个无条件、5 个有条件、20 个双向、4 个必经异常。选择有 13 个无条件、23 个有条件、0 个双向、16 个必经异常。两种切分是同一批位置。

[程序](truth_transfers.py)复用[原始局部真值协议](truth_oracle.md#查询与判分)的公开请求、坐标验证和判分函数。每个位置独立创建 `Inspector`，只用文件名、源码、UTF-8 半开字节范围与 `facts="truth"`。冻结输入及标签分开保存。全部预测封存后才按原序和位置标识配对，摘要变化、错序和漏项拒绝计分。

- `closed` 的四列均正常且方向相同。只有无假设的正确方向计 `unconditional`。
- `normal` 有至少一个正常和至少一个异常见证，正常见证方向一致。只有正确方向且仅明示 `normal evaluation` 时计 `conditional`。其他附加假设独立记账，不与无条件证据合并。
- `mixed` 有相反的正常方向。`abrupt` 四列全异常。两组只接受有原因的未知，即使提供正常求值假设也不能把空域判为恒定。

保留原协议的未决、格式错误、位置错误、错误方向、错误恒定化、调用异常和假设缺失等类别。输出 `groups`、`languages`、`modes`、`pairs` 与 `details`，按对查看两个位置，不做跨组抵消。

## 冻结和复核

| 文件 | SHA-256 |
|---|---|
| 输入 JSON | `53b6bbd1f2c30d1a4c147774e3cf1ab841e9b6e3de5bb9493490938db6bd7634` |
| 标签 JSON | `75976d956b2ac40e52af3ec22323f112d7815085eb6f7bc1a0ff0a4d76c6e621` |
| 评测程序 | `33c6f9f81e8b7026af700b6848522f16851e2f211abb108250a4bf90892d03aa` |
| 复用判分模块 | `13283b5413babe75c0135ebb6e7450a716b85a60d78d1448212a713f4141538c` |
| [模拟测试](../../tests/test_quality_truth_transfers.py) | `0b6845e8cefcea273c53e8e7aafc3f9a2d425a468935ad8cfcb6764e4daede28` |

本轮仅生成清单及执行七项协议自测，未加载引擎。复核使用空输出目录，已有文件不覆盖。

```sh
python -B -m evaluation.quality.truth_transfers freeze --inputs "$out/inputs.json" --labels "$out/labels.json"
python -B -m unittest -q tests.test_quality_truth_transfers
```

后续独立预测使用 `predict --inputs ... --predictions ...`，输出锁定后使用 `score --inputs ... --labels ... --predictions ... --out ...`。
