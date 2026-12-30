# 哪些输入能改变一个条件

同一个参数在表达式里出现多次，不代表它能改变结论。`boolean_outcomes` 计算给定独立输入域中所有结果的数量、各结果的第一个见证，以及单独改变某个输入可以改变结果的轴。若代码或输入超出模型，保留复核。

```python
from jstring import Inspector

source = "def draw(color, edge):\n    return (color and not color) or edge"
start = source.encode().rindex(b"(color")
answer = Inspector({"paint.py": source}).assess(
    "paint.py", start, len(source.encode()), fact="boolean_outcomes",
    contract={"inputs": [{"name": "color", "nullable": False},
                         {"name": "edge", "nullable": False}]}
)["facts"]["boolean_outcomes"]
assert answer["complete"] and answer["verdict"] == "mixed"
assert answer["counts"] == {"true": 2, "false": 2, "null": 0}
assert answer["essential"] == [1]
assert answer["witnesses"]["true"] == [False, True]
```

`essential` 从零编号。这里第一个参数被读取两次，改变它永远不能改变返回结果。给出的第一个真值见证按调用者的输入顺序排列。参数和读取证据使用 UTF-8 半开字节区间，行号从 1 开始。调用者须确认各轴独立，且调用时确实满足声明的基本布尔值域。这个契约没有覆盖函数进入条件、调用图或非布尔类型转换。

## 方法与适用范围

1. 先选完整表达式。十种过程语法支持[简单函数的入口返回及首个条件](boolean_expression.md)。Rust 还支持[单一尾表达式](https://doc.rust-lang.org/reference/expressions/block-expr.html)。不执行调用，也不会为了给出结论而猜测未解析名称。
2. PostgreSQL 支持单表的单列投影或 WHERE 判断。只接受小写、未加引号的普通契约名，各列都需要在表达式里出现。按[逻辑真值表](https://www.postgresql.org/docs/18/functions-logical.html)和[比较规则](https://www.postgresql.org/docs/18/functions-comparison.html)计算。以 `p OR NOT p` 为例，非空时恒真，可空时有两个真值和一个逻辑 UNKNOWN。`p = NULL` 在通常的 `transform_null_equals=off` 语义下总为 NULL。`always-null` 是完整的语义结论，`unknown` 表示工具没有结论。只有 TRUE 会被 WHERE 接受。
3. [内核](../../jstring/boolean_domain.py)把赋值按 False、True、可选 NULL 排列，最后一轴变化最快。两个互斥位集分别记真、假，余位即 NULL。按轴步长移位，对同一组其余输入不变的行比较两个位集，可以检测任何一种结果变化。首个置位按混合进制解回见证。位集最多 65,536 位，输入数 1 至 16，公式最多 512 个节点。语法前端有更紧的形状及嵌套限制。
4. `Inspector.assess` 需要完整契约。0.34 中空列表、超过 16 个输入、重复名称、字段错误会抛出 `ValueError`。在合法输入数内超出组合上限、无法绑定或不支持的语法会返回未决。请勿把接口异常、未决或缺少证据当作可丢弃项。

## 冻结实验与失败

先[登记方案](boolean_plan.md)，冻结引擎、独立结构锚点和计时脚本，再导入[独立样例及评分器](boolean_transfer.md)。每例单独建视图，按两个方向各查两次。保留完整的[首轮评分](results/logic/score.json)、[全部差异](results/logic/observations.json)和[原始证据](results/logic)。453 个位置有 423 个通过，四次回答没有不一致。

| 原始分组 | 通过 / 全部 | 失败情况 |
|---|---:|---|
| 基本逻辑 | 292 / 308 | 16 个 Go 片段无法解析 |
| 多输入逻辑 | 43 / 44 | 1 个 Go 片段无法解析 |
| 可空 SQL | 24 / 24 | 无 |
| 边界 | 10 / 11 | 1 个嵌套 SQL 超过语法预算 |
| 拒绝与未决 | 54 / 66 | 11 个输入数超限抛异常，1 个 Go 片段没有确切选区 |

Go 的 17 个正向片段都把 if 右花括号和下一条 return 写在同一行，中间缺少分号。根据 [Go 的分号规则](https://go.dev/ref/spec#Semicolons)，这两个语句之间没有自动分隔。另一个保护片段把赋值放在返回表达式中。全部仍按原标准计失败。没有改写源码重跑原题。

另有一套[独立绘画练习](boolean-variants/evaluation/quality/boolean_variants.md)。首次 118/130 通过。122 个预期完整位置中 110 个正确，另 8 个拒绝检查全部通过。Go 的 12 个有效长分组声明均返回未决。用独立函数查明，解析器会把声明前段的一些参数名解析为 `type_identifier`，原绑定逻辑无法确认整组类型。原始数据按首次结果保留。

## 从 ast-grep 到复核队列

这里的问题是查找**在所给布尔输入域上恒定的表达式**。不判断实际安全性。按 [11 份课堂选区规则](boolean_locator.md)定位容器，再校验节点字节并提取选区，不能用标准答案补回漏选位置。对每个区间调用同一个公共接口。只有完整的 `mixed` 结果可从这项复核中排除。SQL 的恒 NULL 也计作恒定。对照 [CWE-570](https://cwe.mitre.org/data/definitions/570.html) 和 [CWE-571](https://cwe.mitre.org/data/definitions/571.html) 时应单独区分 SQL NULL 和恒假。原先的字面量规则与目录保持不变。

| 标签 | 已登记 | 选中 | 求解后仍保留 | 定位漏选 |
|---|---:|---:|---:|---:|
| 恒定 | 133 | 127 | 127 | 6 |
| 随输入变化 | 254 | 243 | 1 | 11 |
| 保护 | 66 | 65 | 65 | 1 |
| 额外无标签位置 | 无 | 306 | 306 | 无法计算 |

完整队列 741 → 499，减少 242 个，即 32.66%。有真值的 387 个位置中，若以恒定为目标，定位和追加求解的召回均为 127/133。追加求解没有带来新的漏选。上表的 306 个额外位置全部无标签，不能计作误报或真阳性，也不能据此计算完整队列的精确率。没有新增独立送审评分或 CWE 目录格。

## 性能与复现

Linux A 的[192 组交替对照](results/logic/verification34.json)与[上版](joins.md)使用相同口径。默认 Python PR 首次中位数 21.086 → 20.920 毫秒，P95 为 26.553 → 26.414。混合语言 300 个 `state,constraints` 的首次中位数 140.572 → 140.329 毫秒，P95 为 164.014 → 165.393。变化很小。两台 Linux 和 Windows 的引擎阶段各 2,684 项测试无跳过，[321 份历史对照](results/logic/direct34.json)的原结论与证据保持一致。

[算法对照](results/logic/kernel34-stats.json)使用 7 档规模，每档 8 个交替的批次配对。表中为每次求解的中位微秒，比较朴素 Python 枚举和位集算法。二者都返回完整见证及必要输入。测量不含读取、解析、证据生成或 CLI，也未拿旧版产品充当枚举基线。

| 组合数 | 逐行参考 | 位集 |
|---:|---:|---:|
| 2 | 2.28 | 5.31 |
| 4 | 5.65 | 8.74 |
| 18 | 17.34 | 10.73 |
| 256 | 534.80 | 24.76 |
| 7,776 | 20,142.83 | 63.44 |
| 59,049 | 155,505.23 | 149.81 |
| 65,536 | 290,542.42 | 233.78 |

[Rust 试验](drawing-pr/README.md)调用 ast-grep 的公开编辑接口，使用[更新过的旧树重解析](https://tree-sitter.github.io/tree-sitter/using-parsers/3-advanced-parsing.html)，重新匹配整个文件并回溯局部定义。16 个固定样例中，已有可修改快照且已知编辑区间时，9 组达到了至少 1.10 倍且 24 对中赢 18 对的预设门槛。[追加测量](drawing-pr/audit/README.md)计入版本保留和区间识别后，已缓存旧结果时仍有 9 组达标，从两份源码求解两个版本时 8 组达标。6 个大范围修改在两种追加测量中完整重建更快。首次误用原可执行文件的输出在 `audit/preflight.jsonl` 中保留，核验拒绝该输出，未计入追加测量。

```sh
python -B -m unittest discover -s tests -p test_logic_release.py
python -B -m evaluation.quality.logic
python -B -m evaluation.quality.logic --live
python -B -m evaluation.quality.boolean_cost summarize evaluation/quality/results/logic/kernel34.json
```

`--live` 以本版响应为精确回归标准。另加 `--scanner` 指向 ast-grep 0.51.4 并准备 [ArkTS 和 SQL 语法](boolean_locator.md)，可重新定位全部候选。原登记程序直接运行 `score` 会因 30 项失败返回非零状态。通过离线校验只表示重新算出了相同的记录。
