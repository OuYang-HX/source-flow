# 局部表达式真值的独立预登记

## 要验证的命题

给定一个精确的表达式字节范围，假定从这里开始求值，考察其结果的布尔真值。正常完成包括取得值和完成必要的真值转换。先确认至少存在一次正常完成，再讨论方向。完全没有正常结果的表达式不能据此获得恒真或恒假结论。

这个问题与 `guards` 的路径可达性及参数输入计数分开。外围路径不可达的 18 个位置仍问局部表达式。整条函数字面量指创建的对象，不能用 `state` 对整个函数的返回值总结替代。函数体中的语法和定义时立即求值的子表达式分开处理。

首次登记只用自写无副作用的教学输入、独立语言规则和模拟响应。未查看引擎实现，未做引擎预测。Tree-sitter 只检查源文件无语法错误、选定范围是精确的命名节点、原始字节可回取。全程不导入、不编译、不执行任何教学输入。

## 真值表与见证

只考察普通内建值和纯求值。无运行时注入、访问器、用户重载、资源耗尽或求值期间改变绑定。开放名取普通布尔真、普通布尔假、无绑定三个环境。采用同一环境解释一个表达式的全部位置。无绑定且实际读取会异常，被短路或推迟的读取可能完全不发生。固定输入也保留三列。有限见证只覆盖这些指定语义，无法外推到任意对象协议、宿主环境或并发场景。

手算标签用 `T`、`F`、`!` 表示正常且真、正常且假、求值异常。按以下要求合成每一列，避免把未求值的分支误当成异常。表中每格从左到右对应右侧的 `T`、`F`、`!`。

| 左侧 | 逻辑与 | 逻辑或 |
|---|---|---|
| T | TF! | TTT |
| F | FFF | TF! |
| ! | !!! | !!! |

三元运算逐列选择相应的臂，条件异常时该列直接异常。四种主语言每种枚举 16 个逻辑与、16 个逻辑或、36 个三元组合。ArkTS 只枚举 4、4、8 个闭合布尔组合。其余包括标量、比较、容器与创建时求值、函数对象、空值、被跳过的语法、开放名和必经异常。额外手算项直接标三列，不借用被测分析器生成预期。

- [Python 布尔运算与条件选择](https://docs.python.org/3/reference/expressions.html#boolean-operations)和[内建真值规则](https://docs.python.org/3/library/stdtypes.html#truth-value-testing)区分空容器、标量与函数对象。[匿名函数](https://docs.python.org/3/reference/expressions.html#lambdas)创建时会求值其[默认参数](https://docs.python.org/3/reference/compound_stmts.html#function-definitions)，函数体留到调用。对除零、无效比较和下标越界保留异常见证。
- JavaScript 参照 ECMAScript 的 [ToBoolean](https://tc39.es/ecma262/multipage/abstract-operations.html#sec-toboolean)、[短路与条件选择](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators)、[函数对象创建](https://tc39.es/ecma262/multipage/ecmascript-language-functions-and-classes.html#sec-runtime-semantics-instantiatearrowfunctionexpression)及[数值类型](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-numeric-types)。区分普通 Number、BigInt、空值和容器对象。空值合并按空值性选择，不能套逻辑或的表。
- TypeScript 和 TSX 只测试与 ECMAScript 共用的运行时语法，假定目标支持 BigInt。不含 JSX，不声称通过类型检查、静态诊断或项目构建。见 [TypeScript 运行时与类型擦除](https://www.typescriptlang.org/docs/handbook/2/basic-types.html#erased-types)。[ArkTS](https://github.com/openharmony/docs/blob/master/en/application-dev/quick-start/introduction-to-arkts.md)仅用闭合布尔、比较和条件选择。未向该语言迁移开放名或异常探针。

## 冻结分母

| 语言 | 无条件真 | 无条件假 | 正常时真 | 正常时假 | 双向 | 必经异常 | 总计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Python | 36 | 30 | 11 | 8 | 13 | 38 | 136 |
| JavaScript | 45 | 37 | 10 | 9 | 13 | 37 | 151 |
| TypeScript | 41 | 33 | 10 | 9 | 13 | 35 | 141 |
| TSX | 41 | 33 | 10 | 9 | 13 | 35 | 141 |
| ArkTS | 15 | 15 | 0 | 0 | 0 | 0 | 30 |
| 合计 | 178 | 148 | 41 | 35 | 52 | 145 | 599 |

按文件名、源码及字节范围区分有 599 个独立查询位置。不同语法适配器复用了部分文本。按源码原始字节去重有 299 种，按所选表达式字节去重有 284 种，按语言和表达式字节去重有 593 种。不能把每次查询视作一次统计独立抽样。

## 查询与判分

[程序](truth_oracle.py)分开冻结输入和真值。`predict` 只接收已锁定的输入，逐项构建单文件 `Inspector`，以 `Inspector.at(file, start, end, facts="truth")` 查询完整表达式。分析器只接收文件名、源文本、UTF-8 半开字节范围及事实名。先存公开响应，随后独立评分。错序、漏项、清单或输入摘要变化拒绝评分。单项异常和格式错误保留在原分母。

外层文件、语言、起始行和 `byteOffset` 必须吻合，`facts.truth.byteOffset` 也必须吻合。`complete` 为布尔值，`reasons` 与 `assumptions` 都是非空字符串组成的数组，可以是空数组。完整结论只接受 `complete=true`、空原因和 `always-true` 或 `always-false`。未知必须是 `complete=false`、`verdict="unknown"` 且至少有一个原因。

| 组别 | 见证 | 计分 |
|---|---|---|
| `closed`，326 | 三列均正常且同方向 | 方向正确且无假设计 `unconditional`。带假设的正确方向单列 `extra-assumptions`。 |
| `normal`，76 | 有正常见证，方向唯一，另有异常见证 | 正确方向须显式列出独立假设字符串 `normal evaluation`。仅此假设计 `conditional`，还有其他假设则单列 `extra-assumptions`。缺少必要假设计 `missing-assumption`。 |
| `mixed`，52 | 有真和假两类正常见证 | 只接受有原因的未知，计 `protected`。 |
| `abrupt`，145 | 三列全异常 | 同样只接受有原因的未知，即使给出正常求值假设也不能判定恒定。 |

两组方向题上的未知为 `unresolved`，错误方向为 `wrong-direction`。两组保护项上的任何完整方向结论为 `false-constant`。不把未知、额外假设或保护项与已证方向汇总成准确率。格式无效、位置不符和查询异常分别为 `invalid`、`misplaced`、`exception`。

## 协议自测和复现

使用 Python 3.13.5 和 Tree-sitter 0.25.2，Python 语法包 0.25.0、JavaScript 0.25.0、TypeScript 与 TSX 0.23.2、ArkTS 0.3.0。[九项离线测试](../../tests/test_quality_truth_oracle.py)核对所有三列组合与按需求值的真值表、空域、假设、内部及外部坐标、错序、截断、文件摘要和模拟应答分类。两次生成的输入和标签文件逐字节相同。通过自测只说明协议符合上述判分定义。

| 文件 | SHA-256 |
|---|---|
| 输入 JSON | `35da81f52458c0eb378c1b56f9bbfd3b89e6a7b3c9f40a8352013ee20ae20387` |
| 标签 JSON | `979472dc5b349f8f70bfc0df7bd59338da8edef140ee370d0d28858b480caeec` |
| 评测程序 | `13283b5413babe75c0135ebb6e7450a716b85a60d78d1448212a713f4141538c` |
| 测试程序 | `c28a6c8a48f56ed8672fc3c40b97824ce694975c2b57d3ef26e1e0598756cf7e` |

以下仅复现冻结和自测。将清单写入空目录。输出为含末尾 LF 的紧凑 UTF-8 JSON。

```sh
python -B -m evaluation.quality.truth_oracle freeze --inputs "$out/inputs.json" --labels "$out/labels.json"
python -B -m unittest -q tests.test_quality_truth_oracle
```

后续独立盲跑时先用 `predict --inputs ... --predictions ...`，封存输出后再用 `score --inputs ... --labels ... --predictions ... --out ...`。本轮没有产生任何引擎结果。
