# 0.26 · 从选中的读取回溯到实参

在 PR 里先按位置做语法筛选。对需要复核的实参，可先问 `state` 能否确定值，再选中其中的局部读取或形参标识符，用 `argument_sources` 追踪每条结构路径。找到一条字面量路径仍可能有其他来源。显式文件以外的入口、未展开的调用和预算截断都要留给后续检视。

```python
from jstring import Inspector

file = "card.py"
text = "def draw(width):\n    return width\n\ndef page():\n    n = 6\n    return draw(n)\n"
view = Inspector({file: text})
start = text.encode().index(b"width")
answers = view.at(file, start=start, end=start+5,
                  facts="callers,argument_sources")["facts"]
for path in answers["argument_sources"]["paths"]:
    print([step["kind"] for step in path["steps"]], path["terminal"])
```

这里从形参沿 `parameter-argument` 到 `draw(n)` 的实际参数，再沿 `copy` 到局部定义。终点给出整数文本的文件与位置。`callers` 同时提供直接的形实位置边。按文字拼接、结果分支、未决操作数分别保留路径，不把所有叶子拼成新的可能值。

## 实参证据能回答什么

| 入口 | 支持条件 | 本轮观测 |
|---|---|---|
| [`argument_sources`](argument_sources.md) | Java、Python、JS、TS、TSX、ArkTS。直接位置传参，局部读点或形参声明标识符 | 108 个普通快照的 186 条路径全部恢复。6 个压力快照各恢复 31 / 33，合计 372 / 384，无多余路径 |
| [`input_contexts`](input_contexts.md) | Java 静态调用。按入口到选区的顺序给出 1 到 4 个调用区间及最多 32 行联合输入 | 58 题、155 行，104 行精确值、9 行确定跳过、42 行保持未决。`allCallersCovered` 始终为 null |
| [`argument_slots`](argument_slots.md) | JavaScript、TypeScript、TSX、ArkTS。选完整调用，按声明锚点核对数量和必须显式给值的位置 | 160 处形状吻合，48 处拒答。额外约定 87 处满足、63 处违反、10 处未定 |
| [`named_inputs`](named_inputs.md) | Python 单一关键字收集器、JS/TS/TSX 普通对象参数。目标、参数都选取声明名 | 43 处满足、50 处违反、75 处未决。区分同层重复、内部已覆盖和调用前已阻断 |
| [`assignment_pairs`](assignment_pairs.md) | Go 局部普通赋值，逐对核对声明和可确认的下标 | 73 条可判语句内 67 对相同、94 对不同，24 条保留未决 |
| [`class_state`](class_state.md) | Java 独立普通类或一个方法的直接字段读写 | 20 个类视图和 22 个方法视图吻合，52 个保护项、2 个前端拒绝。465 条边中 81 条来自普通规模组 |

**直接边有一项退步。** 对同一组 354 条去重形实边，原有 `callers` 给出 354 条，新增路径查询给出 342 条。路径查询最多进入 32 个函数，入口也占一个，压力组每题都少两条。其他独立限制还有 6 跳、64 条路径、256 个输出位置和 8,192 个工作计数。截断路径仍在分母内。只需要边的查询可以继续选用 `callers`。旧 `callers` 没有路径和叶子协议，不能据此把它的路径准确率记成零。

### 显式约定与保守处理

`Inspector.assess` 和 `inspect --contract` 接收相同形状的对象。所有位置均指向当前 UTF-8 快照，左闭右开。额外文件必须显式提供，约定内的路径不会触发读取。`input_contexts` 的 `calls` 由 `file`、`start`、`end` 组成，`inputs` 的每一行都是一组不可拆分的实参。输入中的 null 代表未知。前面可能失败的算术会让调用入口未决，位于选区之后的失败不抹掉已确定的到达。

`argument_slots` 使用 `target`、`required`、`minimum`、`maximum`。展开数组中的空位可能贡献一个 undefined，数量达标时仍可能违反显式给值的要求。`named_inputs` 使用 `target`、`parameter`、`keys`、`closed`、`unique`。每个键需给出 `name` 和 `required`。`stage` 为 syntax 或 expansion 时，`effective` 为 null，即使书面键策略允许重复也不表示 Python 已进入函数。默认审查展示省略联合输入、求值结果与 Go 下标值。

[普通脚本语法复查](argument_shape.md)用现有的遍历识别形参、数组与数字分隔符等结构错误。90 个正常计数保留，32 个输入仍由解析器拒绝，另 46 个先前给出结论的位置改为未决。这是对 `arity` 的通用前提检查。没有更改 ast-grep 扫描规则。

### 外部复核与独立留出

- [Go x/tools v0.17.0](https://github.com/golang/tools/tree/0b1f1d4bc227cc2e610854f23e14696becb9e46c/go/analysis/passes/assign/testdata/src) 两份普通赋值测试文本中有 21 条登记语句、10 条带诊断预期，5 条落在事先限定的局部比较范围。旧公开符号投影匹配 2 条，当前配对得到 5 条。其余 5 条诊断未进入本轮计分。适用项都是同槽位，外部语料不能给出该子集上的误报率。未导入、构建或运行目标源码。
- Java 的 `inferred_constraints` 按条件表达式的静态类型处理重载。[单独封存的 336 个快照](overload_trial.md)中，264 个可判点的区间、值集、调用位置、目标与返回类型同时满足要求的数量为 48 → 264。另有 72 个应保护项。返回表达式位置只给出 191 / 264 个，仍缺 73 个。初查中位 760.7 → 858.3 微秒。
- [0.25 的已公开留出](results/positions/projections/sealed-vs-25.json)从 29 到 36 / 38 个有效约束，新增 7 个，开发组答案不变。这是回归成绩。对照 0.25 的 27 份数值证据，26 份在核对版本字段后不变。另一份包含[两条变化](results/positions/numeric-diff-26.json)，原先缺失的类型得到 `int`，方法确切声明为 `static int pair(int x, int y)`，所有值和证据位置不变。再向前的 217 份证据沿用固定方式复算一致。

## 新增的 13 个语言组合

[5 个按语法定位调用的选择器](results/positions/positions.yml)选出 135 个不同文件和选区。调用应满足的约定独立给出。这些例子在实现后编写，仅检查定位和事实组合，全部保留复核。每格都有正反方向的源码和判定。没有给真实缺陷或项目级误报漏报计分。

| 条件问题 | 语法 | 选区数 |
|---|---|---:|
| [235](https://cwe.mitre.org/data/definitions/235.html) 外层字段需要唯一时，两个展开对象是否重复给出同一键 | JS、TS、TSX | 18 |
| [236](https://cwe.mitre.org/data/definitions/236.html) 只允许给定的键，是否送入清单外的项 | JS、TS、TSX、Python | 48 |
| [685](https://cwe.mitre.org/data/definitions/685.html) 展开后的实际参数数量是否落在指定区间 | JS、TSX、ArkTS | 33 |
| [687](https://cwe.mitre.org/data/definitions/687.html) 由声明定位到第二个实参，再查 `state` 的坐标值是否在给定区间 | JS、TSX、ArkTS | 36 |

不能从字段访问推断线程安全，故未给 1058 计分。以上仅给 235 和 236 增加此前没有的条件练习，685 与 687 只补先前空白的语法。[累计矩阵](results/positions/overview.csv)有 157 / 957 个编号具备练习，79 个只到语法、72 个具备专项事实、6 个独立计分。还有 800 个待补。343 个专项事实组合，9,249 个待补格。原有 666 个语法例对、6 个独立计分和 263 个限定构造不适用格保持不变。

## 性能与复算

[三机校验](results/positions/verification26.json)每机通过 2,105 项测试，零跳过，17 份本轮结果逐字节相同。首次预登记题、[旧对照和原答](results/positions/observations.json.gz)及完整输入摘要分开保存。类字段首次旧适配漏记两个前端拒绝，订正后只影响这两行的适配状态，两份均可回读。[登记文件](positions_lock.json)汇集分项的独立记录，以及实现以后的课堂与集成验证，不声称所有题组都是盲测。

同机交替顺序 24 对，540 个调用链问题整组重复耗时中位 20.110 → 17.089 毫秒，配对中位变化 −15.64%。结果只复制已知层次，调用者修改返回容器不会污染快照。首次整组中位为 322.586 → 325.654 毫秒。51 个数值回归问题首次配对中位增加 6.11%。`state` PR 的 192 对中位为 20.657 → 20.667 毫秒，P95 为 26.122 → 27.138 毫秒。保留尾部上升，未对全量 #111 重新计时。

```sh
python -B -m unittest tests.test_positional_interfaces tests.test_positions_release
python -B -m evaluation.quality.catalog 235 TSX
python -B -m evaluation.quality.overload_trial --verify
python -B -m evaluation.quality.positions --out work/positions --go "$GO_ASSIGN_FIXTURES"
```

最后一条需使用新目录、[登记的 Go 文件](assignment_pairs.md)和[语法环境](../cwe/catalog.md)。原始 Go 文件与许可只在本地按字节核验，不进入结果包。单测与历史结果复核无需另行取得这些文件。
