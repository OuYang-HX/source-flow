# 结构事实和项目约定

[原始清单和协议摘要](controls/structural/protocol17.json) · [预定条件](controls/structural/design.json) · [回放结果](results/structural/summary.json) · [逐格计数](results/structural/facts.csv) · [排除与复用](results/structural/coverage.json) · [语言矩阵](results/structural/overview.csv)

0.17 增加 13 种按位置查询的事实。默认审查组合仍为 16 项。所有查询只读取提供的源码，走同一份 Tree-sitter 快照。没有编译、加载目标项目或执行测试片段。普通查询尽量只给观察结果。上限、格式、版本列表或声明位置由调用方显式提供，缺少前提时可以继续送审。

## 从一个位置开始

~~~python
from jstring import Inspector

src = "def paint(dot, wide):\n    if wide:\n        dot(1)\n"
snap = Inspector({"p.py": src})
start = src.encode().index(b"dot(1)")
at = ("p.py", start, start + 6)
count = snap.at(*at, facts="invocations")["facts"]["invocations"]
result = snap.assess(*at, fact="invocations", contract={"maximum": 0})
assert (count["minCount"], count["maxCount"]) == ("0", "1")
assert result["facts"]["invocations"]["comparison"] == "crosses-limit"
assert "comparison" not in snap.at(*at, facts="invocations")["facts"]["invocations"]
~~~

同一文件可通过 `source-flow inspect p.py --facts invocations --start "$start" --end "$end" --contract '{"maximum":0}'` 查询。所有区间都是以零为起点、左闭右开的 UTF-8 字节区间。要求恰好选中语法节点。命令行传一个 JSON 对象，最多 64 KiB，禁止重名字段和非整数数值。只读取位置参数和 `--with-source` 指定的文件。契约中出现的其他文件名不会触发文件读取。文件名和字节位置应从同一轮快照取得，换版后需重新确认位置身份。契约中没有文件内容摘要，旧偏移恰好指向另一个合法节点时无法验证调用方的原意。

### 位置与问题

| 事实 | 所选节点及语言 | 可选或必需的约定 |
|---|---|---|
| [path_counts](path_counts.md) | Java 方法、Python 函数、JS / TS / TSX 普通函数等 | `{"maximum":4}` 比较语句级无环控制流路径数。不会把分支可行性或运行次数算进去 |
| [boxing](boxing.md) | Java 方法 | `{"performanceCritical":true,"maximum":0}` 将该方法指定为性能关键区，统计静态隐式装箱和拆箱点 |
| [invocations](invocations.md) | Java 或 Python 的独立调用 | `{"maximum":3}` 比较每次进入函数时此处的调用次数，保留精确值、区间和跨界三种信息。预算需由调用方确认 |
| [sql_indexes](sql_indexes.md) | SQL 建表语句中的表名 | `{"rows":150,"largeAt":100,"maxExplicit":2}` 比较显式索引数。规模来自调用方，未连接数据库 |
| [api_contracts](api_contracts.md) | Java 方法调用 | 默认看有无直接弃用标记。指定 `blocked` 查项目禁止列表，或提供完整版本表查声明是否可用 |
| [comparison_methods](comparison_methods.md) | Java 顶层类的名字 | 需要 `{"persistent":true}`。只检查必要的比较方法签名是否声明 |
| [serial_fields](serial_fields.md) | Java 顶层类的名字 | 查看闭合声明图中的默认序列化字段，不证明反序列化或运行时行为 |
| [record_comparison](record_comparison.md) | Java 返回的记录比较表达式 | 指定 `record` 的声明名区间、`allComponents=true` 和 `nonNull=true`。区分遗漏成分和完整错配 |
| [array_ownership](array_ownership.md) | Java 原始类型数组的返回语句或字段赋值表达式 | `source` 指向声明的字段或形参名。独立副本要求比引用不同更强 |
| [discarded](discarded.md) | Python、JS、TS、TSX、ArkTS 的纯表达式 | 检查计算值是否进入返回结果，包括无副作用和正常完成前提 |
| [number_formats](number_formats.md) | Python 和 Java 的有界整数解析，另有 Python 字节序 | `{"expected":8}` 或 `{"expected":"little"}`。输出区分数值改变、相同、确定无效和未知 |
| [data_models](data_models.md) | C / C++ 整数返回表达式 | `{"models":["ILP32","LP64","LLP64"]}`。以文档里的完整配置为前提，未从运行机器推断目标布局 |
| [declared_truth](declared_truth.md) | TS / TSX 原始值表达式 | 在严格声明前提下求值。另跑一次擦除类型的分析，详见下文 |

区间字段均为 `{"start":a,"end":b}` 的结构。API 禁用列表为 `{"complete":true,"blocked":[...]}`，每个元素包含 `file`、`start` 和 `end`，指向完整的方法声明。版本表使用 `{"complete":true,"targets":[1,2],"rows":[...]}`。每行在声明位置之外还要给出整数 `version` 和布尔 `present`。缺行、重复、目标声明不一致均不能保证可用。路径和调用次数最大值允许最多 78 位的规范十进制整数或字符串。

表示明确项目选择的 `assess` 不把结果写回普通节点缓存。某些查询必须得到完整的单文件声明环境，附加无关文件也可能导致未决。支持范围和预算按表中各协议执行。审查默认隐藏标量值，依赖假设的事实即便两版字面一致也保留复核。

## 独立验证

固定输入、标签和评分器后才测候选。保留未配对、语法缺失、无效契约和错误版本。最初的 Java ast-grep 规则与六类场景评分器未改。这里选择 17 个编号的局部可验证命题，不沿分类树向上计数。不同语言、无标签题和真实项目的检验结果不能由此推出。

- [2,230 项查询](results/structural/summary.json)中，2,187 项走了公共查询，20 项直接构造旧版树节点或其他公共接口无法表示的输入，10 项契约数值或类型无效，13 项缺失语法树或精确节点。公共查询中另有 2 个 TypeScript 解析失败，位置计分为 `misplaced`，没有真假结论。以上总数含未决和对照。
- 只有 1,008 个选点进入本期局部事实矩阵。记录比较的 27 个齐备对照被两个问题共用，按问题合计 1,035 条。每一个编号与语法组合都要求有不同位置的两种已验证方向。遗漏与错位分开测，不能把同时出现两种情况的输入当成确定反例。
- [预定条件](controls/structural/design.json)给结构路径数设上限 4，给指定关键方法设零隐式转换预算。SQL 在同一源码和位置只取冻结顺序中第一份符合大表条件的完整要求，去掉 21 次重复，剩下 4 个超额位置和 1 个未超额位置。对调用次数只问循环内的选点在声明的单位成本预算下是否超限，排除循环外 10 项、区间跨界 4 项、无预算 4 项和 22 项未决。没有测量平台真实开销。
- 数字格式仅使用第一份备选约定和两侧都能确定整数的情况。CWE-1389 限定为按十进制读入指定非十进制的输入。C/C++ 机器模型的三种结果共同算一道题。Java 的 59 个数组位置里有 6 个只能证明引用不同，缺少完整副本证明。
- [957 个现行编号](results/structural/census.json)中，79 个仅有语法正反例，40 个有局部事实，6 个有固定 Java 场景评分，832 个仍无练习。11 种语法形成 10,527 格，分别有 666 格语法例对、117 格局部事实、6 格评分、263 格所选构造不适用、9,475 格空缺。MITRE 对本项目语言明确列名的 391 格中，309 格空缺。每格对应受控命题及其假设，已计入的正反例都得到预期答案，也不能代替外部测试集的误报和漏报统计。

### 声明约束与反例

在 TS / TSX 中，`declared_truth` 对原始值按真假、空值、类型、已知字面量划分。可选参数包含 `undefined`。表达式使用短路和赋值顺序，先确定有正常到达的输入，再尝试擦掉声明复核。分支前提不能穿过覆盖写入。只在擦掉声明后仍能证明相同方向时去掉 `declared TypeScript types`。该前提要求严格检查、严格空值检查和调用值符合声明。调用方不能假定提交内容已经通过了类型检查。引擎最多检查 128 个探索状态、4,096 步、64 份位置证据和 16 层别名。超预算路径不能用于确定结论。

| 评测 | 旧版或首次结果 | 0.17 结果 |
|---|---|---|
| [独立方向协议](declared_truth.md) 241 个位置 | 0.16 普通真值识别 26 个无前提方向，109 个依赖声明的方向均未确认 | [增量](results/structural/declared_truth-score.json)为 109/109 声明方向、38/38 独立方向，92 个保护项保留未知，2 个无法定位 |
| [27 个附加边界](controls/structural/first-boundaries.json) | 未区分零值类型可能包含的正零与负零，3 项除法方向过强。另有 1 项超范围数字类型给出方向 | [逐项结果](results/structural/declaration-boundaries.json)中 4 项均回到未知。显式初始化时保留实际零的符号 |
| [别名盲测](type_aliases.md) 221 个位置 | 首个结构分析版的 121 个方向均未决，另有 1 次未初始化读取给出了方向。首次支持别名后 102 项方向与前提相符，10 项前提偏多，9 项未决 | [最终配对](results/type_aliases/summary.json)为 75 个带声明、42 个无需声明、4 个前提偏多。100 个保护项均未决 |
| [typescript-eslint](extra_conditions.md) 293 个测试 | 旧版精确区间 0/12，唯一同起点 18/60 | [两者合看](results/structural/summary.json)为 1/12、26/60。仅看新增分析则是 1/12、13/60。没有把同起点计成精确区间 |

别名组剩余的 4 项在普通原始值域上成立。擦除声明的检查另外考虑了浏览器的 [`[[IsHTMLDDA]]` 特殊行为](https://tc39.es/ecma262/2025/multipage/additional-ecmascript-features-for-web-browsers.html#sec-IsHTMLDDA-internal-slot)。该对象参与宽松空值比较时和 [`??` 空值合并](https://tc39.es/ecma262/2025/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators)时的处理不同，工具保留声明前提并按原评分记录为 `extra-assumptions`。

上游诊断未标方向或不能唯一对应时不授予命中。静默组 384 个候选表达式有 53 个原有方向，新增 1 个依赖声明的方向。该项选中逻辑与右操作数，声明为字面量真。方向只在该操作数被求值时成立。不能由此推断整个表达式恒真或上游漏报。两个查询的原始评分各自独立保存在[普通版](results/structural/upstream-ordinary-score.json)和[声明版](results/structural/upstream-declared-score.json)。

## 性能和复现

同一 Linux 主机使用 0.16 的 `32e1bf5` 和 0.17 引擎 `9e99209` 交替运行。每轮 8 对独立进程，在每个进程内预热后测 3 次。保留[第一次](results/structural/timing-aliasengine.json)、[重复](results/structural/timing-aliasengine-repeat.json)、[固定单核 A](results/structural/timing-aliasengine-pin-a.json) 和 [固定单核 B](results/structural/timing-aliasengine-pin-b.json) 四轮。以下是每版合并 96 个样本的中位数和最邻秩 P95，单位为毫秒。每个样本都要求两版完整结果摘要相同。CPU 分配和其他进程会影响数值，尤其是尾延迟。

| 工作量 | 0.16 中位数 / P95 | 0.17 中位数 / P95 |
|---|---:|---:|
| 100 个 PR 位置 | 22.630 / 27.493 | 22.683 / 27.449 |
| 300 个状态与约束查询，首次 | 147.587 / 169.615 | 148.868 / 170.810 |
| 同快照重复 | 9.919 / 13.068 | 10.125 / 13.407 |
| 300 个可达性查询，首次 | 133.000 / 153.300 | 134.043 / 155.246 |
| 同快照重复 | 5.583 / 7.953 | 5.620 / 7.260 |

[专项计时](results/structural/special-aliasengine.json)用 12 轮中位数。241 项类型查询建快照共 8.385 ms，首次共 32.076 ms，重复共 4.386 ms。172 项路径计数对应 12.276、33.715、10.531 ms。每个选点建立自己的快照，有显式要求时重新检验约定。计时不含语法规则扫描、磁盘读写和模型服务。单独保留[初版默认测试](results/structural/timing-structengine.json)和[初版专项测试](results/structural/special-structengine.json)，初版 `44e26dd` 没有后续的别名修正，不与最终版合并。

从仓库根目录运行。前四条无需下载上游夹具。目录须空，所有基准脚本只把夹具当作文本读取。

~~~sh
python -B -m unittest tests.test_quality_structural tests.test_declared_truth tests.test_alias_evidence
python -B -m evaluation.quality.structural --out "$work/structural"
python -B -m evaluation.quality.type_alias_trial --out "$work/type-aliases"
python -B -m evaluation.quality.catalog 1089 sql
python -B -m evaluation.quality.structural --fixtures "$fixtures" --out "$work/full"
python -B -m evaluation.quality.structural_evidence "$work/first" "$work/advanced" "$work/contextual" "$work/lexical" "$work/full" --out "$work/facts.csv"
python -B -m evaluation.quality.structural_timing
python -B -m evaluation.quality.benchmark "$release16" .
~~~

`$fixtures/ts` 使用 [TypeScript 上游锁定夹具和许可证](extra_conditions.md)。合并报告前按[前一期复现说明](lexical.md)在当前引擎重建前四期，五份报告必须使用同一引擎摘要。复现输出保留所有请求的逐项记录，仓内只提供所需的投影、复算输入和摘要，不附上游源码。每轮批量测试同时进行位置、方向、假设与对照检查。
