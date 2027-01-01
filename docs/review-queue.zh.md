# 按问题查看待审记录

在两份提交上用同一条规则生成前后两份记录，捕获名为 `X`。下面只查看所选布尔表达式的结果是否可能变化。

```sh
python -m jstring review --base HEAD~1 --head HEAD \
  --before before.json --after after.json --capture X \
  --facts boolean_outcomes --contract '{"inputs":"parameters"}' \
  --align-boolean-inputs --queue boolean-change --format context-pages -- draw.js
```

函数参数按声明位置对齐。SQL 用 `{"inputs":"columns","nulls":"possible"}` 按列对齐，区分假和 NULL，即使二者都不能通过 WHERE。要比较文本，将分析选项换成以下组合，并选择对应的文本读取记录和文件。

```sh
--facts argument_sources --contract '{"boundary":"function","choices":"composed-text"}' \
--align-text-parameters --queue text-change --format context-pages
```

文本按布尔形参位置逐行比较。改值、新增可达或不再可达都保留。只有两侧事实完整、对齐结果明确相等且计数一致时才暂缓。源码报错、映射或配对受限时保留整个待审队列。未配对和证据不足的项继续待审。

仅 `context` 和 `context-pages` 使用此筛选。页头 `queue.question` 是选定问题，`pending` 为原待审数，`selected` 为保留数，`deferred` 为暂缓数。`offset` 和 `omitted` 相对保留记录计数。原始 `summary`、各项判定和待审票数不变。去掉 `--queue` 可查看全部待审项。

相等仅限所选位置及指定输入契约。参数调序、调用方约束、副作用和其他位置仍需单独检查。暂缓不代表变更安全。

## 多处调用拼出的固定文字，在 PR 前后是否相同

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson --capture X \
  --facts argument_sources \
  --contract '{"boundary":"snapshot","selection":"argument","returns":"text","resolution":"direct-names","callerIndex":"by-name"}' \
  --align-text-origins --queue text-change --format context-pages -- sketch.py
```

在 `draw(left + right)` 捕获 `left + right`。两个调用方分别传 `("co", "ral")` 和 `("cor", "al")` 时，实参保持成对，得到唯一的 `coral`。新版本只传 `("", "coral")` 时，文字比较相等。改成另一种颜色、任一版本有多种可能值或参数保持开放时继续待审。

此开关需要前后成对记录和[文字辅助函数契约](caller-components.zh.md)。`textAlignment` 为 `origins`，`textDelta` 包含结论，完成时附两个版本各自的调用组合数。只有两边都能证明唯一结果并且内容相同时才暂缓。原始票数不变。只比较无转义文字和普通拼接，不比较其他运行效果。见[跨调用固定文字实测](../evaluation/quality/constant_pairs.md)。

## 两种文字处理约定会接受相同的输入吗

选择 `--facts text_acceptance --queue text-acceptance --format context-pages`，把以下 JSON 作为 `--contract` 的内容。下面比较只去掉第一个星形标记和去掉全部标记两种约定。输出只说明接受结果不同的输入行。

```json
{
  "actual": {
    "kind": "rewrite",
    "steps": [{"op":"replace","old":"☆","new":"","scope":"first"}],
    "test": {"kind":"pattern","pattern":"[^☆]+"}
  },
  "expected": {
    "kind": "rewrite",
    "steps": [{"op":"replace","old":"☆","new":"","scope":"all"}],
    "test": {"kind":"pattern","pattern":"[^☆]+"}
  },
  "relation": "different"
}
```

每侧最多四步。替换支持 `all`、`first`、`last`、`prefix`、`suffix`，旧文本需非空，新旧各最多 16 个码点。每步按字面且非重叠替换，生成的内容只会参与后续步骤。`{"op":"normalize","form":"NFC"}` 可用于 NFC、NFD、NFKC、NFKD 规范化，报告附所用的 Unicode 数据版本。各步最多得到 4096 个码点，另有累计工作限制。最终 `test` 可选 `allow`、`deny`、`pattern`、`counted`、[`hierarchy`](../evaluation/quality/album_names.md)。最后一种按分段起点、上行上限和规整要求检查虚拟名称，也可以直接作为两侧条件。文字和替换参数不会写入报告。

这些转换由查询方指定。要解析已支持的源码替换，可另给 `"transforms":"literal"`。Go 还可解析[标准包 path 操作和局部多值赋值](../evaluation/quality/go_path.md)。SQL CASE 需改用显式 `nulls` 约定。详见[手标题与限制](../evaluation/quality/rewrites.md)及[公开 Unicode 对照](../evaluation/quality/normal_forms.md)。

## 对齐输入后，PR 是否改变观察结果

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson --capture X \
  --facts input_influence --contract '{"model":"length","mask":1}' \
  --align-observations --queue observation-change --format context-pages -- draw.py
```

用于两个版本分别选定同一问题的记录。单侧 `mask` 指定允许改变的输入，跨版比较固定每个输入，逐行比较**所有**组合。两侧固定文字分别为 `"red"` 和 `"sky"` 时，单侧均为稳定，跨版本按 `text` 比较会保留，按 `length` 可暂缓。也可以按 `symbol` 或 `structure` 比较指定条件。只有确认前后各形参位置含义一致时才启用。

对于 SQL 用 `--match` 选完整 CASE，可选 `sql-text`、`sql-length`、`sql-structure`，需显式指定 `nulls`。底表及列首次出现的顺序必须一致，允许表别名变化。列调序、只有单侧记录、求解不完整和到达情况改变都保留。选区字节发生变化时可显式加 `--pair-by-context`，仅尝试外部上下文完全相同的唯一配对。详见[逐行差异和测量](../evaluation/quality/ribbon_pairs.md)。

## 在整调用列表中区分使用点与辅助步骤

```sh
python -m jstring review --head HEAD --after calls.json --match \
  --facts handle_state \
  --contract '{"model":"typestate","acquire":"issue","release":"retire","use":"color","transitions":{"prepare":[1,1]},"allowed":2,"branches":"zero-tests","classify":"markers"}' \
  --queue handle-observations --format context-pages -- pad.py
```

每次使用前都要求同一身份已完成准备。参见[分支的完整示例](../evaluation/quality/split_handles.md)。`queue.supporting` 单列已核对本地声明的辅助步骤，`queue.answered` 统计已确认符合状态表的使用点，`queue.selected` 仍需复核。原始报告保留每条记录，包括所有辅助标记。语义不明的调用继续保留。也可用[归还或使用问题](../evaluation/quality/inventory_roles.md)选择观察点。例如 `double-release` 必须检查退回操作本身。可移除 `branches` 限为直线代码。其他[七种对象归还和成本问题](../evaluation/quality/branch_inventory.md)也支持 `branches="zero-tests"`。只想暂缓已有状态答案的使用点时选 `handle-state`。[视图和原画版本](../evaluation/quality/view_frames.md)使用 `model="views"` 和 `handle-state`。[全候选回放](../evaluation/quality/marker_roles.md)给出开销和统计。

## 实参还需继续追踪吗

```sh
python -m jstring review --head HEAD --after hits.json --capture X \
  --facts argument_sources \
  --contract '{"boundary":"snapshot","returns":"expressions","selection":"argument","resolution":"direct-names","operators":"eager","callerIndex":"by-name"}' \
  --queue argument-inputs --format context-pages -- sketch.py
```

也可以用 `{"boundary":"function","selection":"argument"}` 限在函数内。输入是已有规则捕获的**完整实参**。单快照、映射和显式配对可用。新增记录检查当前侧，有前后两侧的记录要求两边都符合。

只暂缓各条路径都已检查、所有叶子均为字面量、图中没有值选择的实参。允许复制、分组、纯运算的多个同时输入和唯一的直接调用关系。多条到达定义、条件选择、一个形参对应多个调用点都保留。即使两条路径的字面量看起来相同，也继续保留。`review` 仍保留原始每条记录的状态、条件和票数。

页头的 `queue.retainedByReason` 用第一项阻碍原因解释保留数。`input` 表示有形参参与，`choice` 表示存在选择，`unknown` 表示求解不完整，`unverified` 包括选区或报告不满足本策略的前提。读取 `queue.selected` 和 `omitted` 检查待处理的条目数。空队列仍输出可审计的页头，调用方可以不把空页发给模型。

前提是提供的快照和名称解析约定适用于这个问题。该视图只处理实参的书写来源，不证明表达式值必相同、运行路径必达、形参由外部控制或提交符合安全策略。图里没有表达的控制依赖和调用效果仍要单独检视。

### 实参各条路径的书写来源是否一致

```sh
python -m jstring review --head HEAD --after hits.json --capture X \
  --facts argument_sources \
  --contract '{"boundary":"snapshot","returns":"locals","selection":"argument","operators":"eager","resolution":"direct-names","callerIndex":"by-name","agreement":"expressions"}' \
  --queue argument-agreement --format context-pages -- sketch.py
```

若两个调用点分别传入 `3 + 5` 和复制自 `(3 + 5)` 的变量，可以暂缓。遇到 `5 + 3`、开放输入、不完整来源或超限仍保留。默认的 `argument-inputs` 遇到选择仍保留。需要函数内判断时可使用 `{"boundary":"function","selection":"argument","agreement":"expressions"}`。更广的算术运算需显式指定 `operators`。不与区间、布尔文字选择或写入效果模型叠加。

`agreement.comparison` 为 `uniform`、`divergent`、`input` 或 `unknown`。`classes` 仅在本图内有意义，报告中不附字面量原文或其摘要。消费可信报告时重新检查图和编号，不能靠编号跨版本比较值。不同的控制条件仍需单独判断。参见[测量和边界](../evaluation/quality/origin_agreement.md)。

## 跨入带局部变量的辅助函数

将上面实参来源命令里的 `"returns":"expressions"` 改成 `"returns":"locals"`，可继续追踪同文件内简单辅助函数里的顺序定义。遇到不支持的写入或不完整的来源图仍会保留记录。见[适用范围和配对测量](../evaluation/quality/helper.md)。

建议按 PR 一起提交同一快照的候选位置，再按 `context-pages` 的页上限发送。只发送有条目的页，另行保留原始报告与分流统计。不要按候选位置裁掉查询所需的调用文件。

## 实参是否落在约定的整数区间

下面假设每个没有上游调用的形参独立取 0 到 7，要求绘图实参在 0 到 15 之间，端点都包含在内。

```sh
python -m jstring review --head HEAD --after hits.json --capture X \
  --facts argument_sources --format context-pages --queue argument-bounds \
  --contract '{"boundary":"snapshot","selection":"argument","returns":"locals","operators":"eager","resolution":"direct-names","callerIndex":"by-name","minParameter":0,"maxParameter":7,"minAllowed":0,"maxAllowed":15}' \
  -- sketch.py
```

两个闭区间均须由用户明确给出。只在各待比较侧都证明落在区间内时暂缓。超出、未知、选区不匹配或报告不完整的条目继续检视。原报告和原投票保留。默认上下文只有关系 `within`、`below`、`above`、`extends` 或 `unknown`。查看具体端点时去掉队列参数，使用 `--format report --include-values`。

同一输入可有来源和数值两个问题。例如 `x - x + 3` 在普通有符号小整数约定下恒为 3，但仍读取形参 `x`，两个队列的保留结论可能不同。区间约定必须覆盖实际输入，并保证普通整数语义。详见[投影假设和测量](../evaluation/quality/linear.md)。

## 指定入口能否走到当前调用

```sh
python -m jstring review --head HEAD --after hits.json --match \
  --facts call_contexts --contract '{"model":"entry","entry":"tick"}' \
  --queue call-contexts --format context-pages -- sketch.py
```

要求原始匹配覆盖完整的调用表达式。同一条规则也可用 `--capture` 指定完整调用。指定入口缺失时继续保留。上下文每条路径给出最靠近入口的至多三处调用位置，超出时单列 `omittedCalls`。完整路径仍可从原报告查看。

对新增条目仅核对当前版本，对涉及两个版本的条目要求双方都确认关系不存在。只要任一侧存在、未决、条件不一致或配对不完整，就继续检视。配置入口时先核实快照及直接调用假设。详见[问题边界](../evaluation/quality/context.md)和[实测结果](../evaluation/quality/context_queue.md)。

## Java 独立调用的返回类型

已有方法声明的位置时，`--match` 选中整个方法，显式提供相关类型的源码，按[返回类型证据](../evaluation/quality/signatures.md)筛选。

```sh
python -m jstring review --match --after methods.ndjson \
  --facts routine_profile --contract '{"group":"snapshot-results"}' \
  --queue discarded-result --format context-pages -- Drawing.java Brush.java
```

队列只暂缓有独立调用、且每一条都能证明确实返回 void 的方法。若声明缺失、候选返回类别冲突或存在未解决的接收者，继续复核。两个版本中任一版本保留疑问就会留下记录。

## 只保留可能越过指定整数范围的调用

[整数变化队列](integer-change.zh.md)可以单独筛选同一输入在两版的到达情况、整数结果或条件真值变化。

[condition-state 队列](../evaluation/quality/tone_condition.md)按实际到达的整数输入核对恒真或恒假，SQL 的第三种真值单独记录。

[guarded-range 队列](../evaluation/quality/shade_guard.md)对完整调用或单列 WHERE 放行范围重新核对。输入区间和允许区间须显式给出。没有可达输入或有未解释的前缀时保留复核。可分别开启[同文件调用方倒查](../evaluation/quality/range_callers.md)和[返回值跟踪](../evaluation/quality/range_helpers.md)。选择[完整实参](../evaluation/quality/range_capture.md)时可直接传捕获名，选择[下标](../evaluation/quality/tile_index.md)时由初始化式确定长度。
