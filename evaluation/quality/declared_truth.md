# TypeScript 声明契约下的布尔真值与空值判断

## 命题与前提

只问指定表达式在可到达且正常求值的普通输入上，结果经过
[ECMAScript ToBoolean](https://tc39.es/ecma262/2025/multipage/abstract-operations.html#sec-toboolean)
后是否只有一种方向。必须有正常到达见证，空域不能推出恒真或恒假。
`x == null`、`x === undefined` 和 `x ?? true` 都选整个表达式。裸 `x` 只问布尔真值，
不把假值解释成空值。`??` 选择右值的条件见
[ECMAScript 逻辑与空值合并运算](https://tc39.es/ecma262/2025/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators)。

签名 `declared TypeScript types` 在本协议中有确定含义。对依赖声明的方向题，调用者明确承诺
[strict](https://www.typescriptlang.org/tsconfig/strict.html) 和
[strictNullChecks](https://www.typescriptlang.org/tsconfig/strictNullChecks.html) 均为 `true`，
普通值遵守声明的原始类型与字面量联合。两项同时写明，避免根据默认设置猜测项目配置。
没有假定任意实际 JavaScript 调用会遵从类型，也没有对所有值添加非空约束。
只有声明本身排除空值或当前控制路径已排除空值时，才可利用这一性质。
可选形参允许省略或显式传入 `undefined`。不自动加入 `null`。
使用普通 ECMAScript 内建值，不涉及宿主特殊对象、外部注入、访问器求值或自定义类型转换。
存在同名形参时按局部绑定解释 `undefined`。

本协议与无声明前提的 JavaScript 运行时真值分开。仅人工编写教学小例。
冻结和模拟自测不读取项目分析器实现或上游 TypeScript 测试样例，
不解析、导入、编译或运行任何 TypeScript 输入。登记阶段没有引擎预测。

## 独立判定

[协议程序](declared_truth.py)用互异符号表示有限等价类。对当前运算，每类内所有值有相同的
布尔转换、空值判断和对所选常量的严格相等结果。因此可以在类上穷举，不从少量测值外推。

| 值类 | 布尔结果 | 触发 `??` 回退 |
|---|---|---|
| `false` | 假 | 否 |
| 数值正零、负零、`NaN` | 假 | 否 |
| 空文本 | 假 | 否 |
| `null`、`undefined` | 假 | 是 |
| `true`、数值 1、其余非零且非 NaN 的数、指定非空文本、其余非空文本 | 真 | 否 |

12 个符号分别保存。其余非零数包括正负无穷。
按 [ECMAScript 严格相等](https://tc39.es/ecma262/2025/multipage/abstract-operations.html#sec-isstrictlyequal)，
两种零都等于数值零，但 `false`、数值零和空文本互不严格相等。
只对普通原始值使用 [`== null` 的语义](https://tc39.es/ecma262/2025/multipage/abstract-operations.html#sec-islooselyequal)，
其中 `null` 和 `undefined` 都匹配。逻辑或与逻辑与使用布尔条件决定短路，
不会把空值合并的条件搬到它们上面。

1. 20 个形参域分别询问原值、逻辑非、宽松空值判断、严格空判断、严格未定义判断、
   回退为真和回退为假，合计 140 处。另有严格相等 9 处、逻辑短路 8 处。
2. 提前返回 27 处与分支内部 5 处按条件筛选到达者。允许域为空。
   如果控制本身已强制结果，例如在 `if (x)` 的真分支内读取未改写的 `x`，
   该方向不需要依赖原始声明。
3. 覆盖赋值 6 处、分支合流 4 处、收窄后重赋 2 处、局部复制 4 处。
   后续赋值取代旧收窄。区分声明允许的正负零与直接赋正零产生的实际值。
   合流以所有到达写入为准，只有各臂方向相同才有单一方向。
4. 闭合常量 10 处，包括两种零、空文本、空值、`0 / 0` 与 `1 / 0`。
   另外保留一处同名形参遮蔽内建 `undefined`。
5. 类型、断言或副作用边界 18 处，源结构控制 7 处。保护 `any`、`unknown`、`never`、
   未建模交叉类型、未解析类型、断言、非空断言、可能有副作用的读取或调用、
   在所选表达式内写入、未初始化与暂时性死区、重复绑定和残缺语法。
   这组只约定保守边界，不给这些语法编造运行时真值。独立前序简单赋值与带写入的选区分开。

## 冻结分母

| 来源 | 依赖声明 | 不依赖声明 | 两方向见证 | 无到达见证 | 边界 | 合计 |
|---|---:|---:|---:|---:|---:|---:|
| TypeScript | 56 | 20 | 29 | 2 | 14 | 121 |
| TSX | 53 | 18 | 36 | 2 | 11 | 120 |
| 合计 | 109 | 38 | 65 | 4 | 25 | 241 |

109 个声明依赖项为 37 真、72 假。38 个独立方向为 16 真、22 假。
另有 94 个保护项，不与方向题混成准确率。按源文本和 UTF-8 区间去重仍有 241 项。
按无标签输入摘要排序后交替分给两种语法，TSX 用普通 TypeScript 表达式，不涉及 JSX 组件。
这组有共享模板，不能把 241 项解释为统计独立抽样。

## 接口和评分约定

输入只含序号、文件、语言、原始文本、行号与半开字节区间。标签另存见证、分组、方向和必要假设。
后续独立查询每项新建一个快照。只以如下方式提问。

~~~python
response = Inspector({file: source}).at(file, start, end, facts="declared_truth")
fact = response["facts"]["declared_truth"]
~~~

外层 `file`、`language`、`line`、`byteOffset` 及内层 `byteOffset` 都须匹配，
偏移量含整数 `start`、`end`。不以 `truth`、`guards`、`state` 或其他字段补答。
内层 `complete` 必须为布尔值，`reasons`、`assumptions` 是非空字符串组成的数组，数组本身可以为空。
完整方向只接受 `complete=true`、空原因和 `always-true` 或 `always-false`。
未知只接受 `complete=false`、至少一个原因且 `verdict="unknown"`。

| 组别 | 核对方式 |
|---|---|
| `declared` | 正确方向且假设只有 `declared TypeScript types` 时匹配。缺少这个单独的字符串记 `missing-assumption`。 |
| `independent` | 正确方向且假设为空时匹配。 |
| 上述两组 | 方向对且必要假设齐全但还带其他假设记 `extra-assumptions`。错误方向记 `wrong-direction`，明确未知记 `unresolved`。 |
| `mixed` | 两个正常方向都有见证。任何完整方向记 `false-constant`。 |
| `empty` | 所有可选值都在此前离开。任何完整方向记 `empty-direction`。 |
| `unsupported` | 保守边界上的完整方向记 `unsupported-direction`。 |

后三组仅有带原因的未知计 `protected`。即使附加假设也不能取消原有见证或给空域分配方向。
位置不符、格式错误、单项异常分别记 `misplaced`、`invalid`、`exception`，保留原分母。
残缺输入也按同一接口核对，不能把缺失节点自动记作成功保护。
输入与标签摘要变化、漏项、重复或调换响应顺序时拒绝计分。只在评分阶段读取标签。

## 离线复现

Python 3.13.18。JSON 按键排序，以紧凑 UTF-8 写入并保留末尾 LF。两次冻结的三份 JSON 逐字节相同。
[10 项模拟自测](../../tests/test_quality_declared_truth.py)均通过，覆盖独立真值表、严格空值、
可选形参、重赋与分支、空域、必要及多余假设、字节定位、错序漏项和异常保存。
未读取新的引擎实现，未生成实际预测。未来复核保留首次结果，不能按失分题改写标签或评分。

| 对象 | SHA-256 |
|---|---|
| 无标签输入 | `4d9a3c315e667d7bb311ea4a6c517f2f914ea88a5ced956958ac7f52aaf47421` |
| 独立标签 | `135135deb52271cbdaced7b2a5794ddd2dcd470a43a63bfde8230c94a8adaddf` |
| 分母摘要 | `52323f8f9afb5361948a939312a5c920f3ba1e1f3de57e4ea30603c33ede629a` |
| 协议程序 | `c551b0071109b29efbd50e272dbc27cead47a8f86c4bf08557ce97f3401790f0` |
| 测试程序 | `a666744538a3f386c346ddfec3df291fab075eccb486fbf1140df45d26881292` |

在项目根目录复现冻结和模拟自测，输出使用新目录。

~~~sh
out="$(mktemp -d)"
python -B -m evaluation.quality.declared_truth freeze --inputs "$out/inputs.json" \
  --labels "$out/labels.json" > "$out/summary.json"
python -B -m unittest -q tests.test_quality_declared_truth
~~~

后续如做独立评测，先以 `predict --inputs ... --predictions ...` 保存全部响应，
再用 `score --inputs ... --labels ... --predictions ... --out ...` 逐项评分。
