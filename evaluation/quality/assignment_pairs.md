# Go 普通赋值两侧的声明对应

## 预登记

[Go 赋值规范](https://go.dev/ref/spec#Assignments)区分求值和依次写回两个阶段。每个右操作数在赋值前取值，各目标随后按从左到右的次序写入。按[声明与作用域](https://go.dev/ref/spec#Declarations_and_scope)及[短声明](https://go.dev/ref/spec#Short_variable_declarations)确定局部名称所指的声明。同一块内复用的旧变量仍指原声明，内层新声明在短声明完成后生效。[下标规则](https://go.dev/ref/spec#Index_expressions)要求检查容器种类以及范围。Map 写入可能创建键，不能仅由语法相同推断无变化。

选择一个完整的普通赋值语句。按顺序比较目的和来源的局部槽位，记录精确声明和表达式的 UTF-8 半开区间。对单一局部容器的可证常数下标，槽位还包括元素序号。整条语句的 `same`、`different`、`mixed` 表示所有配对相同、所有配对不同、两者都有。重复目标会带上前后是否另有写入的标记。即使配对相同，也不能由此得出该语句冗余、可删除、无效或有错的结论。

### 固定官方教学对照

使用 [golang/tools v0.17.0 的 assign 测试目录](https://github.com/golang/tools/tree/0b1f1d4bc227cc2e610854f23e14696becb9e46c/go/analysis/passes/assign/testdata/src)，commit `0b1f1d4bc227cc2e610854f23e14696becb9e46c`。该版本也用于另一个位移主题，两个主题的输入文件没有交集。[assign](https://pkg.go.dev/golang.org/x/tools/go/analysis/passes/assign) 是普通语言质量检查。选取目录全部两个 Go 诊断文件，修复后文本的 golden 文件不属于诊断输入。按 [analysistest 的约定](https://pkg.go.dev/golang.org/x/tools/go/analysis/analysistest#Run)解析同一行的 `want` 注释，每个原始期望模式对应这一行唯一的普通赋值。上游给出行和诊断模式。精确字节、声明与元素对应由此评测另行手工登记。上游没有提供列号和声明身份的独立真值。

| 只读文件 | SHA-256 | 普通赋值 | 期望诊断 | 局部选区行号 |
| --- | --- | ---: | ---: | --- |
| [a.go](https://github.com/golang/tools/blob/0b1f1d4bc227cc2e610854f23e14696becb9e46c/go/analysis/passes/assign/testdata/src/a/a.go) | `5c98fe200ba512b74d476b97ed2f06788b9b270ef8ad82f83f9c5054724cf6f9` | 15 | 7 | 18、35、38、41 |
| [typeparams.go](https://github.com/golang/tools/blob/0b1f1d4bc227cc2e610854f23e14696becb9e46c/go/analysis/passes/assign/testdata/src/typeparams/typeparams.go) | `4449556cbb9387aa9242d5ca8150aa0562ae875057c90b902613da24f542a32e` | 6 | 3 | 20 |
| [LICENSE](https://github.com/golang/tools/blob/0b1f1d4bc227cc2e610854f23e14696becb9e46c/LICENSE) | `2d36597f7117c38b006835ae7f537487207d8ec407aa9d9980794b2030cbc067` | | | BSD-3-Clause |

仅对未改动文本中的局部参数和具有已知长度、无外部操作的局部容器选区进行查询，保留完整诊断分母。其他位置只作语法清点。

- 5 个有标注的位置未进入查询。第一份的第 20、22 行和第二份的第 22、24 行涉及指针接收者字段，第一份第 46 行需解引用没有证实可用的指针。
- 11 个静默位置均未进入查询。第一份第 25、27、28 行和第二份第 27、29、30 行含调用、状态操作或通道接收。第一份第 49、50、51、54、58 行涉及映射写入或间接访问。静默没有负例含义。
- 筛选独立于预测。查询的 5 个位置全部有正标注，因此不能据此估计误报率。原始 10 条标注覆盖、5 条可选标注的一致性和被排除的项目分别报告。未运行或编译 Go、未导入样本、未运行上游分析器。仓库仅保存来源、摘要、位置及汇总，不再分发外部文本。

[清单脚本](assignment_pairs.py)核对原文、许可和全部位置，官方清单摘要 `a76aef8313faf620cb82de28fde77ffab3512a2fd5eb594940a7fb4001d7bbc5`。用原始文件名在仓外的同一输入目录提供上表三份文件。

### 独立课堂补测

手写绘图变量及声明身份标记，按笛卡尔积构造三目标配对，另有重复目标、分组声明、同块复用、内外层遮蔽、返回参数、接收者、局部常数下标及保护控制。保留 97 个不同的文本与位置组合，整句 18 个全部相同、25 个全部不同、30 个混合、24 个应未知。可判部分的 161 个独立位置中 67 个同槽、94 个异槽。独立输入与标签合并摘要 `152165b2c45e4a48ba1dc0d373c1831ef774073baf9983c9e043d8acd80688e6`。

按声明身份生成标签，核对语句、每个操作数及标识符和声明的字节位置、配对方向、重复目标、假设和重查稳定性。任一配对证据错误时整条语句及其所含位置均不计成功。完整未知必须有原因且不提供部分配对。公共正例与独立正反、控制分别统计。

旧对照按语法提取每侧直接标识符，要求 `symbols` 对每侧均给出完整唯一声明和对应读写位置，外部按位置配对。对整体调用 `comparands`，左侧另查 `uses` 以记录已有回答。它们分别处理二元比较和写入后的读取，不将其拒答计作配对错误。

```sh
python -B -m evaluation.quality.assignment_pairs freeze hand.json
python -B -m evaluation.quality.assignment_pairs freeze upstream.json --fixtures "$FIXTURES"
python -B -m evaluation.quality.assignment_pairs old old-hand.json
python -B -m evaluation.quality.assignment_pairs old old-upstream.json --fixtures "$FIXTURES"
python -B -m evaluation.quality.assignment_pairs typed typed-hand.json
python -B -m evaluation.quality.assignment_pairs typed typed-upstream.json --fixtures "$FIXTURES"
python -B -m evaluation.quality.assignment_pairs typed reversed.json --reverse --verify typed-hand.json
```

## 实现与初测

[新查询](../../jstring/assignment_pairs.py)的入口为 `describe(flow, file, node, unit)`，选择一条完整的 Go `assignment_statement`。只接受普通等号和等长的左右表达式列表。逐个返回零基 `index`、`status`、`left`、`right`、`earlierWrite`、`laterWrite`，后两个标志只涉及本次赋值列表的写入次序。每侧记录操作数位置、`identifier`、`declaration` 及可选 `element`。若任一位置不支持，整句保留未知，不输出部分配对。要求普通有效的 Go 声明环境，未评估构建标签、包是否被构建或程序能否编译，包括泛型夹具的 Go 版本条件。

- 首先使用当前函数的词法绑定。遇到标量读写索引无法处理的组合时，沿用相同的作用域与可见性索引，并补充变量分组和混合短声明。只接受能确认的函数局部变量、参数、接收者及命名结果，不声称两份不同声明所持的值或所指对象也不同。
- 元素只在单一配对下处理。要求同一声明、同一语句列表、没有介入的基变量访问，基变量为局部定长数组、直接数组或切片字面量、取新数组字面量地址。长度与下标须能直接核对。映射、动态下标、跨容器、间接或带调用的表达式均不外推。
- 文件不超过 16,384 字节和 4,096 个语法节点，函数不超过 2,048 个节点，赋值不超过 2,048 字节、256 个节点和 16 个配对。声明回退沿用词法索引的深度限制。下标接受至多六位的规范十进制整数，字面量最多 64 个未显式标键的直接整数元素。重复目标检查对不超过 16 个配对做两两比较，不枚举容器内容或执行语句。

### 结果

| 数据 | 旧声明位置投影 | 新配对查询 |
| --- | --- | --- |
| 官方入选 5 条 | 2 条可还原，3 条未决 | 5 条与位置及手工声明依据相符 |
| 独立 73 条可判语句 | 2 条可还原，71 条未决 | 73 条相符 |
| 独立 161 个可判配对 | 1 同、1 异可还原，其余 159 条未决 | 67 同、94 异全部相符 |
| 独立 24 条保护 | 21 未知，3 条可由旧接口给出方向 | 24 未知 |

旧投影中另有常量、过深分组与超出文件预算三条保护得到方向，反映适用域差别，未判为旧接口误报。两套数据的旧 `comparands` 和 `uses` 均没有直接提供完整配对。新增查询的可判项都带假设。独立正反项中按槽位相同为正例计算，67 个正例和 94 个反例均正确，误报和漏报各为零。两种接口在入选位置均无错向、证据错位、异常或重复不稳，正逆序文件分别完全相同。

官方原始分母 10 条标注中仅 5 条受测，均为正例。余下 5 条标注与 11 条静默未查询。不能把未测试位置当负例，或把该结果解释为覆盖完整检查器。上游语法在开发前可见，该对照仅用于迁移复核。

| 全量记录摘要 `rowsSha256` | 独立 | 官方局部对照 |
| --- | --- | --- |
| 旧投影 | `250e03b036e066fa3b854f6199f890976f0187407e970b97bb6766546d3f419e` | `87e5f3402b88dad5a0ef28d6eee02f11c2017e997764ac16436eb50f127a83eb` |
| 适配首轮 | `eba1fc375f47376e1fbae8227a3c2d2e1448fc773339ee86aac874aa4de6edf9` | `b5b80e1bf2f3d61b134425ccf433e98a9d0f867e23c56561d538ffd5edebf024` |

仅用 97 条独立语句测时。Linux x86-64、Python 3.13.5、tree-sitter 0.25.2、tree-sitter-go 0.25.0。单进程固定一核，预热一轮后正反交替七轮。对每条语句先建独立快照并定位，再测首次和同快照立即复查，核对完整答复。每轮进程 CPU 总时间的中位数为旧投影 25.50 和 11.16 毫秒，新对象接口 21.98 和 12.74 毫秒。旧投影含多次公开查询，新接口仅做一次对象调用，未测默认入口，不能据此推断普遍加速。

公共接入后可用下面的命令复核 `Inspector.at(..., facts="assignment_pairs")` 与对象接口答复。首轮独立验证只运行 `old` 和 `typed`。

```sh
python -B -m evaluation.quality.assignment_pairs public delegated-hand.json --verify typed-hand.json
python -B -m evaluation.quality.assignment_pairs public delegated-upstream.json --fixtures "$FIXTURES" --verify typed-upstream.json
python -B -m unittest discover -s tests -p 'test_assignment_pairs.py'
```
