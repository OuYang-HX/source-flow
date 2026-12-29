# 短数字文本与字节序的显式约定

[目录 #198](https://cwe.mitre.org/data/definitions/198.html) 对应教学中上游约定的字节序。[目录 #1389](https://cwe.mitre.org/data/definitions/1389.html) 对应把其他进制的数字按十进制读取。这里的输入只有写在单个课堂调用中的固定字面量。调用者必须另行指定期望格式。对同一字面量、同一解析操作和同一有符号性，只替换格式，比较两种解释。没有推定上游约定、真实输入来源、可达性或程序是否存在缺陷。

## 公开事实与契约

`jstring.number_formats.describe(flow, file, node, unit)` 要求选中完整调用。返回 `kind="number-format"`、`family`、实际 `format`、状态、假设和 UTF-8 字节区间。字节序另外保留 `signed`。当指定 `contract=NumberFormatContract(file, node, expected)` 时，期望字节序为 `big` 或 `little`，期望进制为 2 至 36 之间的整数。契约绑定到同一树的确切调用。

| 状态 | 含义 |
|---|---|
| `value` | 在已声明假设下可得整数，返回规范十进制字符串 |
| `invalid` | 适用语法下可以确认该转换会被拒绝，无数值。格式参数本身非法时 `format` 为 null |
| `unknown` | 绑定、表达式、参数形式、预算或契约不可确定，`complete=false` 且有原因 |

有效和明确拒绝两种结论都可为 `complete=true`。带契约才有 `expectedStatus` 与 `comparison`。只在对应一侧得到整数时提供其 `value` 或 `expectedValue`。两项为需要脱敏的原始数值。报告不含原始字节序列、数字文本或自由命名的格式参数。

- 两侧都得到整数时，格式相同为 `same-format`。格式不同、数值相同为 `same-value`，数值改变为 `different-value`。
- 任一侧明确拒绝解析，比较为 `invalid`。可分别检查 `status` 和 `expectedStatus` 确认哪一侧无值。未确认的解释或不匹配的契约为 `unknown`。

## 语义边界

- Python 3.13 仅单模块中的独立表达式或单个普通函数的唯一返回表达式。要求标准内建 `int`、稳定模块环境和 UTF-8 源码，排除同名形参、函数、其他绑定、非 ASCII 声明和不支持的编码声明。依据 [int](https://docs.python.org/3.13/library/functions.html#int) 处理默认十进制、显式 2–36 进制、可选符号、两端普通空格和匹配二、八、十六进制的前缀。自动进制零、Unicode 数字、分隔下划线、转义文本、拼接与动态值留作未知。
- 依据 [int.from_bytes](https://docs.python.org/3.13/library/stdtypes.html#int.from_bytes) 和 [字节字面量语法](https://docs.python.org/3.13/reference/lexical_analysis.html#string-and-bytes-literals) 接受单个 1 至 8 字节的 ASCII 或两位十六进制转义字面量。默认大端、无符号。显式有符号时按最高有效字节和全宽二补数解释。空序列和更长序列保留未知。Java 未做字节序投影。
- Java 21 仅封闭单文件、无导入的单个普通类和无参数 `int` 方法的直接返回。只支持标准 [Integer.parseInt](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Integer.html#parseInt(java.lang.String,int)) 的字符串与可选进制重载。Java 不剥除 Python 式前缀或空格。只接受带可选正负号的合法数字，结果要求落在有符号 32 位范围内。非标准类绑定、同名类型和未确认的调用留作未知。
- 两种文本输入均限 32 个 ASCII 字符，显式进制参数为最多两位的十进制字面量。原文限 16384 字节和 2048 个语法节点，调用限 256 字节和 128 个节点。逐位累乘累加，工作量随字面量长度线性增长。未执行、编译或导入任何教学输入。

## 预登记和复核

先冻结[课堂输入、位置、数值表和比较标签](number_formats.py)，再采集既有 `value` 基线，最后才引入独立计量。字节序表手写无符号及有符号两种读法，进制表直接标出两个结果，大数边界按位权给出。冻结阶段不调用宿主语言的目标解析器。

| 调用 | 总数 | 有值 | 明确无效 | 未知 |
|---|---:|---:|---:|---:|
| Python 字节序 | 56 | 43 | 1 | 12 |
| Python 进制 | 45 | 23 | 6 | 16 |
| Java 进制 | 44 | 21 | 14 | 9 |
| 合计 | 145 | 87 | 21 | 37 |

| 约定比较 | 不同值 | 异格式同值 | 原格式同值 | 任一侧无效 | 未知 | 总数 |
|---|---:|---:|---:|---:|---:|---:|
| Python 字节序 | 28 | 15 | 43 | 1 | 12 | 99 |
| Python 进制 | 14 | 5 | 23 | 14 | 16 | 72 |
| Java 进制 | 11 | 5 | 21 | 31 | 9 | 77 |

145 个调用与 248 次派生比较均符合冻结标签。各调用的第一项比较使用替代格式，已知原格式时另有一项原格式对照。两张表分母分别保留。**按 #1389 的方向**只取实际为十进制、要求其他进制且两侧都有效的比较，其中 Python 有 9 项不同值、3 项同值，Java 有 8 项不同值、3 项同值。另有 8 项其他方向的进制差值。#198 在显式约定下得到 28 个差值和 15 个异格式同值。

原 `value` 在 145 个调用上均未知。两轮测量前后这个旧查询的逐项摘要不变。Linux 同机两轮在原查询后新增 145 次计量累计 8.18、7.92 毫秒，248 次带契约重新计量累计 11.38、11.27 毫秒。这些是共享模板的课堂测量，不代表实际项目的调用分布或处理成本。

- 输入与期望格式摘要为 `6df3a03aa9f7de69ee501a2fc9298a23164a3cbb2d4c73999863e669c3e10d68`。
- 含标签的规范化摘要为 `ddf909771054b9ee8c478a2a082d3f007bafd9f5418da7f58a8c412dcb5bff91`。
- 逐调用原查询摘要组成的列表摘要为 `78387709bfa537398e563b13b78c011e91c83cd970cb433d03c1958bb82dbcf1`。

在已安装依赖的独立环境使用尚未创建的输出文件复现。

```sh
python -B -m evaluation.quality.number_formats --mode freeze --cases formats.json
python -B -m evaluation.quality.number_formats --mode baseline --cases formats.json --out original.json
python -B -m evaluation.quality.number_formats --mode measure --cases formats.json --out measured.json
python -B -m unittest discover -s tests -p 'test_number_formats.py' -v
```
