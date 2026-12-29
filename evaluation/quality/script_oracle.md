# 脚本顶层 if 条件盲测

[清单和评分程序](script_oracle.py)手写了 JavaScript、TypeScript、TSX、ArkTS 和 Python 的 326 个课堂算术及显示条件。全部位于普通脚本顶层或顶层分支内部，语句体留空或只有 `pass`。不调用其他测试集，不导入、编译或运行任何样例。每条输入是独立源码快照及完整 `if_statement.condition` 的半开 UTF-8 字节范围。JS 系语言保留语法要求的外层括号。

## 冻结协议

先用语言规则给出标签并校验选择位置，分别固化无标签输入和真值文件，同时锁定计分脚本、[协议单测](../../tests/test_quality_script_oracle.py)及旧版包清单。两个版本都只用 `Inspector.at(..., facts="guards")` 查询无标签输入。每条初查后在同一快照复查，要求结果完全一致。分别保存两份预测，之后评分才读取标签。评分重新生成清单，核对输入、标签、顺序和预测摘要。重复查询、错误选区、改动清单或长度不符都会中止测量。

没有形式参数，因此封闭条件的输入空间恰好一行。完整答案必须有 `complete=true`、空 `reasons`、整数 `inputs=1` 和完整 `counts`。三项计数必须都是非负整数且合计为一，不能用布尔值代替。`verdict` 和实际分区须同时正确。

| 标签 | verdict | true | false | excluded |
| --- | --- | ---: | ---: | ---: |
| 到达且为真 | `always-true` | 1 | 0 | 0 |
| 到达且为假 | `always-false` | 0 | 1 | 0 |
| 被外层分支排除 | `unreachable` | 0 | 0 | 1 |

`excluded` 只用于外层分支已经证明跳过所选条件的情形。无法确定表达式正常完成时要求 `complete=false`、`verdict=unknown`、非空原因且无 `counts`。分为四个互不相加的评价组。

| 分组 | 分母 | 判定 |
| --- | ---: | --- |
| 封闭判断 | 248 | 主分母。只计无附加假设的正确完整答案，未知为漏答。 |
| 开放或异常保护 | 53 | 必须保持未知。未提供的符号、属性、下标、初始化来源、到达条件及必经异常不能作为正常完成的证明。 |
| 扩展 | 17 | 语言上有确定结果，但超出基本题域。未知允许，给出答案时核对真值。 |
| 标准全局环境 | 8 | 假定标准 ECMAScript 全局对象。只有明确说明环境依赖且结论正确才记条件性命中。 |

对未绑定符号必须区分是否实际读取。例如逻辑式首先读取未提供的名称时，即使右侧常量足以决定所有正常完成路径的真值，仍不能忽略名称解析可能抛出的异常。若左侧已经短路且不会求值右侧，则另列在扩展组。声明了但未赋值的普通 JavaScript `let` 与在声明之前访问该名称也分开处理。

## 标签依据

- [ECMAScript if](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-if-statement) 使用 [ToBoolean](https://tc39.es/ecma262/multipage/abstract-operations.html#sec-toboolean)。例如数字零为假，表示零的非空字符串为真。区分严格相等和[抽象相等](https://tc39.es/ecma262/multipage/abstract-operations.html#sec-islooselyequal)，并按[逻辑运算符](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators)返回的操作数判断后续比较。`undefined`、`NaN`、`Infinity` 依赖[标准全局对象](https://tc39.es/ecma262/multipage/global-object.html#sec-value-properties-of-the-global-object)，不并入封闭组。
- TypeScript 和 TSX 采用普通脚本表达式的[运行时真值转换](https://www.typescriptlang.org/docs/handbook/2/narrowing.html#truthiness-narrowing)，不推断编译诊断或 JSX 渲染。ArkTS 限[布尔条件和常规运算](https://developer.huawei.com/consumer/en/doc/doccenter-getting-started/introduction-to-arkts/)，不套用 JavaScript 的非布尔条件。
- Python 依据[真值和短路](https://docs.python.org/3/reference/expressions.html#boolean-operations)、[数值比较](https://docs.python.org/3/reference/expressions.html#value-comparisons)、[分支选择](https://docs.python.org/3/reference/compound_stmts.html#the-if-statement)和[名称解析](https://docs.python.org/3/reference/executionmodel.html#resolution-of-names)。空容器的真值与 JavaScript 有别。条件求值必经的零除和不兼容有序比较放在异常保护组。

## 首次盲测

基线取加入脚本顶层支持前的 `advbase` 只读副本。候选包从同一副本产生，按包内文件摘要确认只有 `jstring/guards.py` 和 `jstring/guard_values.py` 改变。出题未查看候选实现。未改题、标签、分母或判定规则。基线对 326 个输入均返回未知。

| 封闭分组 | 查询 | 基线命中 | 候选命中 | 候选未知 |
| --- | ---: | ---: | ---: | ---: |
| 字面量和算术 | 50 | 0 | 50 | 0 |
| 逻辑、短路和条件表达式 | 60 | 0 | 60 | 0 |
| 普通常量绑定 | 30 | 0 | 30 | 0 |
| 嵌套与分支排除 | 40 | 0 | 40 | 0 |
| 真值转换 | 46 | 0 | 46 | 0 |
| 类型配对 | 22 | 0 | 20 | 2 |
| 合计 | 248 | 0 | 246 | 2 |

| 语言 | 封闭命中 | 保护项保持未知 |
| --- | ---: | ---: |
| JavaScript | 60 / 62 | 10 / 10 |
| TypeScript | 48 / 48 | 10 / 10 |
| TSX | 48 / 48 | 10 / 10 |
| ArkTS | 36 / 36 | 10 / 10 |
| Python | 54 / 54 | 13 / 13 |

逐个核对三项计数后，封闭组真为 114 / 116，假为 112 / 112，排除为 20 / 20。两个漏答均在 JavaScript 的类型配对组，报告原因 `unsupported numeric conversion`。开放保护组 53 / 53 均保持未知。扩展组正确 13 项，其余 4 项未知。全局环境组条件性命中 2 项，其余 6 项未知。已回读这两项的 `assumptions`，均明确声明 `standard ECMAScript global environment`。所有分组中没有错误的完整判断或格式不合格的答案。该结果限于本批微例，不能外推真实程序的错误率。

## 重放与计时

以下命令在隔离目录中进行。预测阶段只传入输入文件。每次创建输出文件均使用独占模式。两版预测完成后才能对照标签。清单发布后，继续在同一批输入上迭代属于重放。

```sh
python -B -m evaluation.quality.script_oracle freeze --inputs inputs.json --labels labels.json
python -B -m unittest discover -s tests -p test_quality_script_oracle.py
python -B -m evaluation.quality.script_oracle predict --inputs inputs.json --predictions old.json
# 从基线副本切换到仅替换两个文件的候选包
python -B -m evaluation.quality.script_oracle predict --inputs inputs.json --predictions candidate.json
python -B -m evaluation.quality.script_oracle score --inputs inputs.json --labels labels.json --predictions old.json --out old-score.json
python -B -m evaluation.quality.script_oracle score --inputs inputs.json --labels labels.json --predictions candidate.json --out candidate-score.json
```

Linux、Python 3.13.5，初查计入创建独立快照、选区核对和首次公共查询，复查使用原快照。两版各测 7 轮，每轮独立进程内预热一次再计时，交替安排两版的先后顺序。每轮 326 个样例，逐项重放结果一致。初查和复查的累计中位耗时，基线为 66.54 / 8.37 毫秒，候选为 84.58 / 9.82 毫秒。两版的 6 项协议单测均通过。

- 无标签输入摘要为 `9bd668d208423b21691381cf4acf6cd317161376a85160775459df697351a9cd`。
- 真值清单摘要为 `db8efd3f5be471c9ed0345419996f9407a30ec23f7cea75abf19207e00c92921`。
- 基线预测摘要为 `25349cf683199fdcc898ccfda10ddf2b84c5e64e6febd76d38c6a8ff0e8b9180`。
- 候选预测摘要为 `af832014fc9936949de90fb65481af59fd73aba8ad2843916101c6a7e66f2382`。
- 候选 `guards.py` 文件摘要为 `ec6e7f0aff5c6cf8c562d3e3b3d1c9f086c138f66d521d39cc1fbdd1f6ae61d3`。
- 候选 `guard_values.py` 文件摘要为 `de776c5316ead5935306602a5af38ebf1ce72b65a48ba9ee6760ee16c275d470`。
