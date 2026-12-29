# TypeScript 与 TSX 文件内类型别名和收窄盲测

## 独立登记

仅问选定表达式在函数入口参数取遍允许值、控制流到达该处且求值正常时的布尔方向。
范围包括文件内和函数体内声明的别名、两条别名组成的联合、位置可选参数、
早退后的控制流、条件真分支、局部副本及条件和连续写入。嵌套函数以自身入口为起点，
不推断外层调用者是否真的调用它。所有题目都是手写模板构造的独立单文件教学片段，
没有模块解析、构建、调用外部函数或运行样例。只保留单个明确位置。
登记和模拟评分可在完全没有分析器的目录运行。

依据 [TypeScript 类型别名](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html#type-aliases)，
别名沿用被命名的类型域。按[声明占用的名称空间](https://www.typescriptlang.org/docs/handbook/declaration-merging.html#basic-concepts)，
同名值与类型别名可以共存。参数和返回前的写入按
[控制流收窄和赋值](https://www.typescriptlang.org/docs/handbook/2/narrowing.html#assignments)分别更新。
对依赖声明的判断，沿用 [declared_truth 协议](declared_truth.md) 的
`declared TypeScript types` 假设，明确要求 `strict` 和
[`strictNullChecks`](https://www.typescriptlang.org/tsconfig/strictNullChecks.html) 同时为真，
普通实参遵循声明。[可选参数](https://www.typescriptlang.org/docs/handbook/2/functions.html#optional-parameters)
允许省略或传入 `undefined`，不会由可选性引入 `null`。
普通 ECMAScript 环境排除宿主特例、钩子、代理和自定义转换。
这些条件只约束此协议，不能证明真实调用遵守 TypeScript 类型。

## 有限模型和保护项

由手写类型域与谓词表共同生成源码和标签。数字分正零、负零、NaN、选用的非零字面量、
其余非零数。文本分空串、选用的非空字面量、其余非空文本。另有两个布尔值和两个空值。
按 [ToBoolean](https://tc39.es/ecma262/2025/multipage/abstract-operations.html#sec-toboolean)
区分布尔方向。严格相等时两个数值零相等，与布尔假不相等。
[空值合并](https://tc39.es/ecma262/2025/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators)
只对两个空值使用右项。类型擦除后另补大整数零和剩余真值，覆盖这批谓词能区分的
所有普通运行值。模型只在当前谓词下穷尽，不适合直接推广到算术、成员读取或新比较项。

`witnesses` 每行保留入口等价类、当前或已复制的原始值等价类、最终布尔方向。
`excluded` 保存被提前返回或分支排除的入口类。赋值改写当前值，原始值副本保持不变。
`erased` 在同一路径去掉类型限制后重新枚举。它用于判断声明假设是否必要。
当声明域没有正常到达见证时，即使擦除类型后有单向结论，仍要求未知。

预定别名链按显式声明数计，包含参数直接指向的声明和末端声明。
2 到 8 层及 16 层列入方向题。17 与 18 层是预算保护，超限未知属于这次查询契约，
不代表 TypeScript 语言上限。循环、重名冲突、外部未决类型、泛型遮蔽、未初始化读取、
暂时性死区和未受约束的类型均进入范围外保护。部分控制故意不满足类型检查。
范围外项不提供方向见证，也不声称不存在更强的静态证明。

## 固定分母与评分

| 分类 | TS | TSX | 总数 | 预期 |
|---|---:|---:|---:|---|
| declared | 39 | 36 | 75 | 真 31、假 44，精确要求声明假设 |
| independent | 21 | 25 | 46 | 真 17、假 29，假设为空 |
| mixed | 35 | 34 | 69 | 双向都有见证，未知 |
| empty | 5 | 5 | 10 | 无正常到达见证，未知 |
| unsupported | 11 | 10 | 21 | 适用边界保护，未知 |
| 合计 | 111 | 110 | 221 | 121 个方向题和 100 个保护项 |

每个源码与半开 UTF-8 字节区间组合只出现一次。两种语法按组内摘要排序后的总序号交替分配。
独立冻结时用 Tree-sitter 的 TS 和 TSX 语法分别静态核验，221 处均无语法错误且精确对应
表达式节点。这项检查不进行语义类型检查。预测只使用
`Inspector.at(file, start, end, facts="declared_truth")`，与原协议共用位置和结果投影。
要求文件、语言、行号、外层和内层字节区间准确。方向题要求 `complete=true`、
正确的 `always-true` 或 `always-false`、空理由和完全相同的假设集合。
未知要求 `complete=false`、`unknown` 和非空有效理由。方向题拒答、保护项误判、
假设偏差、位置错误、查询异常和无效响应各自计入原始分母。预测缺行、增行或重排会被拒绝。

## 复核

输入和标签为规范 UTF-8 JSON，末尾有换行。封存 SHA-256 如下。

| 文件 | SHA-256 |
|---|---|
| inputs.json | `941002ef2ebf94cd03a54c726e389e2322c750580186caeb8fc7432c693c249b` |
| labels.json | `b90a4d0ea627fbc5d8f37af32e8d82edd95dbbee7140b1e296441f5e3ab9c46d` |
| type_aliases.py | `5574a78271873427db8b73c5a1af49ea5bf22c07fa3558228ffb35118a17c1fc` |
| declared_truth.py 评测协议 | `c551b0071109b29efbd50e272dbc27cead47a8f86c4bf08557ce97f3401790f0` |

新目录中用以下命令重新登记并运行纯模拟自测。每个命令的输出文件都要求事先不存在。

```sh
python -B -m evaluation.quality.type_aliases freeze --inputs inputs.json --labels labels.json
python -B -m unittest discover -s tests -p 'test_quality_type_aliases.py'
```

仅由独立测量方在指定版本上调用下列两个子命令。预测阶段只取输入，评分阶段才读标签。

```sh
python -B -m evaluation.quality.type_aliases predict --inputs inputs.json --predictions predictions.json
python -B -m evaluation.quality.type_aliases score --inputs inputs.json --labels labels.json \
    --predictions predictions.json --out score.json
```
