# ECMAScript 系列局部写入的独立保留集

## 命题与样本

只问一个精确的局部标识符写入完成后，在下一次覆盖、退出或结构循环前，
哪些位置可能首先读取这个绑定。按普通路径上的求值事件判定。一个词法读取不证明
值影响最终输出，也不证明赋值可以安全移除。夹具只包含手写课堂计数与排版片段。
登记时不读取引擎实现、既有评测题或答案，不编译、导入或执行任何目标源码。

111 个模板，301 份不同源码，306 个不同查询位置。相同源码的不同写入是不同选择，
按语言、完整源码和起始字节去重。JavaScript 111 项、TypeScript 110 项、
TSX 64 项、ArkTS 21 项。后两者只做兼容语法迁移。重复的结构并未计为独立模板，
这些数据不能外推到完整语言、UI 框架或真实程序。

271 个位置有方向，35 个范围保护要求未知。模板采用手写事件与控制转移，
在展示任何预测前固定输入、位置表、路径证据和评分协议。标签不依赖被测程序。
Tree-sitter 的 JavaScript、TypeScript、TSX、ArkTS 语法仅用于事前核验。
全部选点及证据锚点均对应完整标识符。仅故意缺失语法的控制发生解析错误。
该核验不等于语义类型检查。

## 判定方法

* 假设普通求值与非异常域内的调用正常完成。函数值不捕获所选绑定，
  排除外部钩子、反射和动态改绑。普通函数既可来自同文件，也可由参数提供。
  读取成员的基对象或下标会读取其中出现的词法绑定。写入属性不会直接覆盖变量槽位。
* 语义顺序取自 [ECMAScript 实参列表](https://tc39.es/ecma262/2025/multipage/ecmascript-language-expressions.html#sec-argument-lists)、
  [赋值](https://tc39.es/ecma262/2025/multipage/ecmascript-language-expressions.html#sec-assignment-operators)
  与[短路运算](https://tc39.es/ecma262/2025/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators)。
  简单标识符左值求引用时不读取旧值。复合赋值和自增有先读后写两个事件。
  赋值表达式向外传递结果本身不另记词法读取。
* 分支按结构路径处理。非字面条件的多次出现各自选择，不推断它们之间的值相关性。
  对[枚举和迭代语句](https://tc39.es/ecma262/2025/multipage/ecmascript-language-statements-and-declarations.html#sec-for-in-and-for-of-statements)，
  登记零次、一次、再次进入与无读写的回边。这里每次迭代只需寻找第一个绑定事件。
  如果发生事件，它已经决定该路径。若可在无事件情况下重复，保留结构上的循环终点。
  循环中选定的写入再次发生时可以在同一源码坐标覆盖自己。该模型不声称具体集合会无限迭代。
  [switch](https://tc39.es/ecma262/2025/multipage/ecmascript-language-statements-and-declarations.html#sec-switch-statement)
  按选择入口、顺序贯穿、跳出及默认路径组合。
* 路径表使用标识符锚点和独立事件顺序。大写是写，小写是读，D 是选定写入，
  感叹号是退出，星号是循环。路径结束默认退出。只统计执行到所选写入的路径，
  取其后第一个事件。全部有首读为 `must`，全部停于覆盖、退出或循环为 `never`，
  两者兼有为 `may`。捕获、动态绑定、声明冲突、暂时性死区、语法缺失以及复杂异常
  等边界单列 `unknown`，不由空路径集合得出方向。

## 评分

每个查询都新建单文件 `Inspector`，调用 `at(file, start, end, facts="use_paths")`。
输入文件不含路径和标签。外层要求文件、语言、从 1 开始的行及 UTF-8 半开字节范围一致，
事实类型要求 `local-write-uses`。有方向时要求 `complete=true` 和空理由。
定义必须精确对齐，定义与首读均须给出非负整数 `slot`、`block` 和 `id`，
首读与定义的绑定一致。覆盖终点必须给出非负整数定义编号。
首读和覆盖分别按文件、行和字节区间比较位置集合。退出与循环按种类合并。
编号本身不作为独立真值。未知要求 `complete=false` 及非空理由。
预测缺行、增行、串序或登记摘要不同将拒绝计分。

方向正确与证据精确分别登记。方向正确但首读或停止集合有差异时，不能计为精确回答。
方向相反或错误收窄、未决、保护项越界、坐标偏差、查询异常和无效返回各有独立类别。
`exactByConditions` 只计方向和证据都正确的回答，按显式空假设、带条件、
未报告假设分列。假设文本保留原值供复核，不把缺失列表解释成无假设。
七项模拟自测涵盖路径位置、查询接口、拒答、方向、条件、证据偏差和篡改。
本说明不含首轮预测。

## 复核

| 文件 | SHA-256 |
|---|---|
| inputs.json | `e04ba0afdd37f154775c48de5ecbfe7c6f8535d93e995f93ddb2f478a6b22423` |
| labels.json | `f2f55f5e76d75fae3baea8833b5c01fd2a9ae4f2cf138ff2f40b23c353c70621` |
| ecma_effects_oracle.py | `561ca7ceff78578c22d84f8d8f3073d24ca8207dee9d24d57b6e28d03e08394b` |
| test_quality_ecma_effects_oracle.py | `3a86524c1fff377c504b80b2c1276644996f0bead9772cf21f1659d5e8ec2fb8` |

在项目根目录重新登记和运行模拟测试，输出文件需事先不存在。

```sh
python -B -m evaluation.quality.ecma_effects_oracle freeze --inputs inputs.json --labels labels.json
python -B -m unittest discover -s tests -p test_quality_ecma_effects_oracle.py
```

由独立测量方在锁定引擎版本后预测，再读取标签评分。

```sh
python -B -m evaluation.quality.ecma_effects_oracle predict --inputs inputs.json --predictions raw.json
python -B -m evaluation.quality.ecma_effects_oracle score --inputs inputs.json --labels labels.json \
    --predictions raw.json --out report.json
```
