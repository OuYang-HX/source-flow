# 教学对象状态与别名的局部真值留出组

## 预登记与证据

给定有限属性表、共享引用和局部布尔值，从选定表达式开始判断正常完成时的方向。只包含教学展示状态和局部对象。保留单次写入、连续写入、更新后的旧值、条件选取对象、嵌套替换、引用重新绑定、删除与重新建立字段等情形。前缀只更新新建的局部对象，所选表达式只读。没有外部调用、用户钩子、代理、并发变化或自定义原型。

[程序](truth_heap.py)先构造抽象对象状态机，再从同一组结构化指令生成输入文本。预期只由状态机给出。生成文本只供 Tree-sitter 核对目标表达式、父字段和 UTF-8 半开区间。未导入、执行或编译任何教学输入，未读取既有预测。

1. 三个形参已经正常绑定，先转换成布尔值。后续操作只观察这三个布尔值和普通容器。从 `000` 至 `111` 穷举八种组合，所有别名与分支在同一组合中共享唯一对象表。
2. 每次分配产生新的对象编号。变量或字段保存布尔值或引用编号。复制布尔值会固定当时的值，复制编号会共享后续字段变化。重新绑定引用只更新目标位置。删除只允许在前缀中对已有字段执行。前缀如读取缺失字段、未初始化本地变量或无效引用，会直接拒绝生成。
3. 在同一最终状态上分别求两种语言的选区结果。记录比较、身份、成员存在性、短路和条件选择实际需要的各次读取。未进入的分支没有读取事件。每次观察后保持对象表和所有绑定不变。
4. `labels.json` 的 `states` 按组保存初始布尔输入、分支、读取、分配、写入、删除事件和最终状态。`rows` 按查询顺序给出组名、位置编号、八列结果、每一列的读取轨迹和异常种类。完整证据可从组名及列号回查。`T`、`F`、`!` 表示正常真、正常假、求值异常。

Python 依照[赋值规则](https://docs.python.org/3/reference/simple_stmts.html#assignment-statements)、[对象身份](https://docs.python.org/3/reference/datamodel.html#objects-values-and-types)和[普通字典](https://docs.python.org/3/library/stdtypes.html#mapping-types-dict)语义。直接索引缺失键产生异常，空字典为假。JavaScript 按 [OrdinaryGet](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-ordinaryget)、[OrdinaryDelete](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-ordinarydelete)和 [ToBoolean](https://tc39.es/ecma262/multipage/abstract-operations.html#sec-toboolean)处理。使用普通自有属性，标准原型中没有题中所用的同名字段。缺失属性的值为 `undefined`，以它为后续访问的基值则异常。空对象为真。对象之间只比较身份，值相等只用于标量。

## 固定分母

| 语言 | 无条件真 | 无条件假 | 条件真 | 条件假 | 双向 | 必经异常 | 位置数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Python | 42 | 22 | 7 | 7 | 21 | 8 | 107 |
| JavaScript | 43 | 24 | 5 | 6 | 23 | 6 | 107 |
| 合计 | 85 | 46 | 12 | 13 | 44 | 14 | 214 |

20 个基本状态转换组各 4 个选区，9 个规模变化组各 3 个选区。107 对选区在两种语言分别观察，6 对实际预期不同。共 232 份前置状态和 1,712 次真值观察，这些都是位置级标签的证据，不再累加到分母。完整源码有 214 种，目标表达式按字节去重有 109 种。与此前三份真值清单交叉比对，源码和选区字节交集均为空。

规模变化组是原分母中的 54 个位置，分别改变重复写入数量、连续分支数量、嵌套路径深度。各档规模为 3、11、27 次写入，1、5、12 个分支，2、5、9 层嵌套。包含无条件真 36、无条件假 6、双向 12。生成目标只展开有限语句，没有循环。参考状态机每列最多 64 条实际转换、32 个对象、每个路径最多 12 段、每份源码最多 4096 字节。本组实测最大值包括 29 条转换、10 个对象和 1438 字节源码。超限属于生成错误，不能作为异常标签。这些限额只约束参考模型。被测查询的预算耗尽保留未知，不预设其应支持的深度。

## 判分与调用

沿用[局部真值协议](truth_oracle.md#查询与判分)。每个位置使用全新的 `Inspector`，仅传单文件源码、文件名、选定字节区间及 `facts="truth"`。检查外层和内部位置、`complete`、`verdict`、`reasons`、`assumptions`。原样封存响应再独立评分。

- `closed` 的八列均正常且方向一致。仅方向正确、无附加假设的完整回答计 `unconditional`。
- `normal` 至少有一次正常和一次异常，正常结果方向一致。方向正确且唯一显式假设为 `normal evaluation` 才计 `conditional`。额外假设和缺少必要前提分别保留。
- `mixed` 至少有一个真、一个假。`abrupt` 八列都异常。两组均只接受有原因的未知，不能用额外假设把空域视为恒定。

按 `groups`、`languages`、`families`、`scales`、`pairs` 和 `details` 读取结果。这些视图共享分母。保留未决、证据格式、错误方向、错误恒定化、假设、错位与调用异常分类。缺项、重排或清单哈希不符会拒绝评分。

| 锁定项 | SHA-256 |
|---|---|
| 输入 JSON | `a4a8c7e7fc317f37e0b13faa173c95b22429423f178ba13c9bcb84d5657738dc` |
| 标签与证据 JSON | `066b300eb5854c64811d937d069cf257a538b4b4689f6b8a21480d2f8703fe45` |
| 评测程序 | `97068ad5efa7f022bc8bdc622f2c996093eb2d4805821a6fee5be727ff9644a2` |
| 复用判分模块 | `13283b5413babe75c0135ebb6e7450a716b85a60d78d1448212a713f4141538c` |
| [协议自测](../../tests/test_quality_truth_heap.py) | `9ca6b243a1cdaa8f3e45d751b2693b41d4f1aa30b42d5c6c5486caaa15c8a991` |

本轮仅生成清单和运行九项模拟自测。独立回放全部事件、比对读取与最终状态，并对部分结果做手算核对。自测还覆盖全部八列结果分类、参考模型限额、应答配对与假设约束。未加载引擎。复核使用空输出目录。

```sh
python -B -m evaluation.quality.truth_heap freeze --inputs "$out/inputs.json" --labels "$out/labels.json"
python -B -m unittest -q tests.test_quality_truth_heap
```

后续独立预测使用 `predict --inputs ... --predictions ...`，封存输出后使用 `score --inputs ... --labels ... --predictions ... --out ...`。
