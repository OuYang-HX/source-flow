# 可达、必正常且无副作用的表达式值

## 命题

[CWE-1164](https://cwe.mitre.org/data/definitions/1164.html) 包含不影响功能的代码和不可达代码等多种情形。
这里只问一个窄问题。在普通无参函数从入口执行时，指定完整表达式是否确定到达、必定正常求值、
无可观察的副作用，且其结果是否没有被使用。只考察小型、闭合的标量语法。

- `discarded` 仅用于普通表达式语句。`returned` 仅用于显式返回语句的直接返回值。
  两者都必须先证明前三项条件。返回方向只表示向调用方交付值，不能断言调用方最终使用它。
- 不可达、未建模、证据缺失或潜在异常均保留未知。不推断外部程序实际调用了此函数，
  不计时序、调试跟踪、反射及资源耗尽。没有自动删改或保证任意文本删除保持语法与行为。
- 只接受一个普通顶层无参函数，前置局部绑定限直接确定的简单标量。
  状态证据来自局部声明与函数入口，不能把函数外的同名值当作常量。
  不执行或编译测试输入。没有导入其他真值查询的内部实现。

## 语言依据

[Python 表达式语句](https://docs.python.org/3/reference/simple_stmts.html#expression-statements)
在交互模式下可能显示结果。[函数体首个字符串](https://docs.python.org/3/reference/compound_stmts.html#function-definitions)
可能成为文档字符串。排除脚本、字符串语句、生成器以及移除后只剩空套件的情形。
[ECMAScript 表达式语句](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-expression-statement)
具有完成值。这里依据[普通函数调用](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-ecmascript-function-objects-call-thisargument-argumentslist)
区分普通完成与显式返回。保护[指令序言](https://tc39.es/ecma262/multipage/ecmascript-language-source-code.html#sec-directive-prologues-and-the-use-strict-directive)，
包括删除前一句后可能成为指令的字符串。只接收有显式分号的简单语句。
[TypeScript 和 TSX](https://www.typescriptlang.org/docs/handbook/2/basic-types.html#erased-types)
只按共有的 ECMAScript 语法提问，不处理 JSX，不检查类型。
[ArkTS 表达式语句](https://yoyocat.github.io/ArkTSSpec/8_statements.html#expression-statements)
依据公开的规范镜像，仅问布尔逻辑、整数比较和布尔选择，不外推任意运算符。

## 冻结输入与评分

[清单程序](discarded.py)从教学表达式和独立手写真值生成 281 种源文本。
按文件、源码、UTF-8 半开字节选区区分共 495 个不同查询。同一表达式分别放在语句和返回位置。
两输入逻辑、三输入条件选择完整枚举布尔域。分支样例按条件取值和选点所在臂直接决定是否到达。
提前返回、不可达、指令、文档字符串、调用、重载可能性、错误选点、超预算均保留。
每种语言的 37 个控制包含边界保护，不能把未知当作一般负例。

| 语言 | 丢弃 | 返回 | 控制 | 总数 |
|---|---:|---:|---:|---:|
| Python | 34 | 32 | 37 | 103 |
| JavaScript | 34 | 32 | 37 | 103 |
| TypeScript | 34 | 32 | 37 | 103 |
| TSX | 34 | 32 | 37 | 103 |
| ArkTS | 24 | 22 | 37 | 83 |
| 合计 | 160 | 150 | 185 | 495 |

预先标记 310 个入口、47 个绑定、20 个分支条件、10 个前序表达式和 310 个选点。
完整回答须逐字段匹配方向、证明条件和按执行顺序列出的位置。
未知必须有原因且无部分证据。缺失节点与查询异常单列，漏项或错序拒绝评分。
查询前仅接收无标签输入，先封存首版答案再读取标签。不按模板名、具体位置或结果修正规则。
如发现实现错误，保留原始证据后另行归因。作者知道组合方式，不能把它当作外部盲样本。

预算为单个文件 8192 字节、1024 个语法节点、48 个执行块、16 个局部绑定以及 16 层表达式。

| 首版对象 | SHA-256 |
|---|---|
| 输入 | `8e3255a5fa07bb326b1c2d709a663c4c99e1f166ce35d578bbe255225bba9258` |
| 标签 | `a0a084ea0362701d1872ea60851263bbb0480a2a1a5f13d6f7d412f008636430` |
| 分母摘要 | `9dc9a6ebbdd09f28f04996118aad79e2225cbc3d3ea335d82c64fe4bd818105a` |
| 清单和评测程序 | `8faad47d664dd49a5a1f34fb9f01a7a66324fe16fe37b0a7db911518eb50da97` |

在项目根目录运行，输出使用新建目录。

~~~sh
out="$(mktemp -d)"
python -B -m evaluation.quality.discarded freeze --inputs "$out/inputs.json" \
  --labels "$out/labels.json" > "$out/summary.json"
python -B -m evaluation.quality.discarded predict --inputs "$out/inputs.json" \
  --predictions "$out/answers.json"
python -B -m evaluation.quality.discarded score --labels "$out/labels.json" \
  --predictions "$out/answers.json" --out "$out/score.json"
python -B -m unittest -q tests.test_discarded
~~~

## 实现与首次复核

[模块](../../jstring/discarded.py)的 `describe(flow, file, node, unit)` 接收完整语句值的精确节点。
选区保留表达式自身的括号，排除 `return` 关键字和分号。只读取指定文件已有的语法树。

1. 从已有的 `unit.cfg` 读取语句、分支与返回边。要求普通函数体，显式块和完整的控制流信息。
   仅允许前置、唯一、直接的 Python 局部赋值或脚本语言的 `const`。
   每次引用都用 `unit.bindings` 核对声明身份。
2. 逐个检查所有操作数的语法，包括短路跳过的操作数和未选中的表达式分支。
   只接受小十进制整数、布尔量、已知对应的局部引用、括号、有限的标量运算与条件选择。
   调用、属性和索引、赋值表达式、字符串、生成器、未知重载等保留未知。
   已有的 `scalar` 按实际求值次序给出精确、有限的结果，不能证明时停止。
   例如有确定短路时跳过的数字运算不影响结论，跳过的任意调用仍超出语法边界。
3. 以声明事实和分支布尔结果选择实际的 CFG 边，从入口沿唯一确定的路线走到选点。
   遇到提前返回或无法到达时不给完整结论。证据依次记录函数名、局部绑定名、
   分支条件、先前表达式及选定值的精确位置。没有返回标识符文本或表达式原值。

在固定的标量和语法预算内，每个执行块至多做一次标量查询。按源码顺序整理块的开销为
`O(B log B)`，控制流走访为 `O(B + E)`，其中 B 是块数，E 是边数。
这项局部事实不能代替对任意函数、循环、异常或有副作用表达式的分析。
未知也不说明表达式一定抛出异常。例如非有限数字或超出精确表示范围时也可能停止。

Linux、Python 3.13.18、Tree-sitter 0.25.2，Python 与 JavaScript 语法包 0.25.0、
TypeScript 与 TSX 语法包 0.23.2、ArkTS 语法包 0.3.0。
先用独立的小例确认接口，锁定实现和 495 条回答后才加载标签。未按结果修改首版。

| 语言 | 丢弃且证据匹配 | 返回且证据匹配 | 明确未知的控制 |
|---|---:|---:|---:|
| Python | 34 / 34 | 32 / 32 | 37 / 37 |
| JavaScript | 34 / 34 | 32 / 32 | 37 / 37 |
| TypeScript | 34 / 34 | 32 / 32 | 37 / 37 |
| TSX | 34 / 34 | 32 / 32 | 37 / 37 |
| ArkTS | 24 / 24 | 22 / 22 | 37 / 37 |

310 个完整方向和 185 个边界项均与首版约定相符，无缺失选点或查询异常。
两次独立查询循环耗时 146.47 和 143.54 毫秒，含首次导入、单文件快照构建及可编码性检查。
两次回答逐字节一致。[9 项离线单测](../../tests/test_discarded.py)通过。
这些数字反映自写小例的边界，不能外推为一般代码库的准确率。

| 首版封存对象 | SHA-256 |
|---|---|
| 登记页 | `e0edd5a739729b229dbfd9f589902e52c137379485beb78695d90450034b8994` |
| 模块 | `2017d1c58ad5aa18f4475091c976cf48ee4a3687b4d1abf252d1ea581241e78b` |
| 单测 | `dc008a7eab71d69459bc823929ced1aab940dec3a39bae22204afd54b64e7a6b` |
| 回答 | `a66233ce0251023011ce281cf9595161c179f6bf938c3a101cb13e0afe380222` |
| 评分 | `7bc0ea0e0db45eec356daea0dac81bf16e9167d84ff633782e608c3fbbbc20be` |
