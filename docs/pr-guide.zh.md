# 用已有 ast-grep 命中检视 PR

## 新版只扫变动文件

假设 CI 已有基线提交的完整 ast-grep 记录 `base.ndjson`，这次只改了辅助函数。先为两版给出同一份检视范围，包含观察点、依赖文件，以及在任一版本出现的新增和删除路径。`files.json` 是相对仓库根目录的路径数组。

```json
["Palette.java","Brush.java"]
```

```sh
source-flow review-scope --base HEAD~1 --head HEAD --files-from files.json
```

`scan` 列出要在新版重新扫描的文件，`reuse` 列出可沿用基线命中的路径，`removed` 列出删除的文件。用 `--scan-only` 可以只输出 `scan` 的 JSON 数组。命令读取 Git 提交，无需切换工作树。为避免两步之间分支移动，CI 可以使用输出中的两个完整提交 ID。

使用同版本的定位器、语法、规则和配置，对新版提交中 `scan` 的每个文件执行完整文件扫描。结果保存为 `changes.ndjson`。扫描成功且没有命中时，文件可以为空。扫描失败或中断时不能当作零命中使用。随后按原来的捕获或计划运行。

```sh
source-flow review --base HEAD~1 --head HEAD --files-from files.json \
  --before base.ndjson --after changes.ndjson --after-changes \
  --plan examples/palette_change.json --format context-pages
```

[完整示例](object-sharing.zh.md#只改辅助函数的-pr)可以在本仓库直接运行 `python -m examples.palette_change`。它对两份内存快照运行 ast-grep。旧版两条命中都在 `Palette.java`，新版只扫 `Brush.java` 得到零条命中。还原的两条位置在新版的源码环境里重新分析，仍能发现共享关系、写入和比较结果都发生了变化。

- `--after-changes` 需要两侧记录，支持 `--match`、`--capture`、`--bindings` 和 `--plan`。省略开关时，`--after` 保持原本的完整新版含义。
- 同路径、字节相同且解析语言一致时才会复用位置。文件内只改一个空格也必须重新提供该文件的全部命中。改名按旧路径删除和新路径新增处理。`.h` 的语言归属改变或无法唯一识别时重新扫描。不能把未变文件的记录再混入增量流。
- 扫描条件变动、缺少完整基线或包含跨文件匹配规则时，提供两侧的完整扫描。CI 可加入[扫描收据](scan-receipt.zh.md#增量扫描收据)核对路径、提交、规则和原始记录。没有收据时，扫描完整性及规则一致性由调用方保证。
- 报告 `recordReuse` 记录 `baseRecords`、`changedRecords`、`reusedRecords`、`headRecords` 和新版要扫的文件数 `changedFiles`。`--max-records` 计算基线和还原后的新版两侧总量。`--stats` 中的 `reusedRecords` 指语法命中数，和原来的求解复用数分开。
- Python 调用 `review` 或 `review_rules` 时传 `after_changes=True`。用 `jstring.review_delta.changed_sources(before, after)` 取得新版扫描范围，用 `scope(pair)` 取得两版路径分类。仅处理显式选中的源码和提供的记录，不会自行发现清单外的新观察点。

## 选择匹配与问题

同一次扫描包含多条规则时，可用 [`review --plan`](../evaluation/quality/mixed_review.md) 按规则选择捕获、问题和队列。两侧各读取一次定位结果，共享语法树。也能[对同一条命中分别检查多个捕获或契约](../evaluation/quality/review_questions.md)。

规则捕获了数组变量时，可在[调用实参处核对序列边界](../evaluation/quality/sequence_argument.md)，用同次调用的另一个实参作为长度。

规则已知预期条件时，可用[布尔逻辑契约](../evaluation/quality/palette_logic.md)检查表达式等价性，SQL 可独立检查 WHERE 放行集合。

如果规则匹配整个调用，可以[直接指定显示哪些实参、追到哪个入口的哪些形参](../evaluation/quality/entry_slots.md)。

假设规则匹配 `return $X`，想知道绘图标记的值由哪些局部定义和形参组成。以下命令使用已安装的 `source-flow`，在目标仓库根目录执行。

## 直接问指定参数能否改变最终文本

[例子](../examples/word_review.py) 使用仓库的 [Java 标题规则](../examples/caption.yml) 两次扫描，除 ast-grep 外不需要项目工具链。在已安装项目依赖的仓库根目录运行 `python -m examples.word_review`。它只写临时源码。若二进制不在 PATH 上，可设置 `AST_GREP` 为其完整路径。

入口 `paint(String ink, String paper)` 中，只允许第一项变化。PR 把外层 `ink.equals("blue")` 改为 `ink.startsWith("blue")`，三个接收点的源码没改。

| 调用 | 旧版 → 新版 | 处理 |
| --- | --- | --- |
| `caption(ink + paper)` | 固定 → 可变 | 留审 |
| `caption(paper + ink)` | 固定 → 固定 | 内层相等条件仍在，暂缓 |
| `caption(ink.trim())` | 未知 → 未知 | 未建模的方法，留审 |

对两次扫描分别保存的真实记录，可以这样选择同一问题。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson \
  --capture TITLE --facts argument_language \
  --contract '{"model":"text","question":"changes","selection":"argument","entry":"paint","inputMask":1,"conditions":"local"}' \
  --queue argument-language --format context-pages -- Palette.java
```

[原文变化](../evaluation/quality/exact_words.md)是同一个版本里固定其他输入后的变化。旧版和新版分别求解。两版均固定不能证明两版常量相等，若要检查常量是否被改动，应另行[比较跨版文字](review-queue.zh.md)。

## 1. 先核对新版的一条记录

假设新版 `draw.py` 使用 UTF-8、LF 换行，无 BOM。

```python
# 蓝
def line(x):
    mark=8+x
    return mark
```

取新版扫描结果 `after.ndjson` 中的一行。每行一个 JSON 对象，保留整条匹配和单个捕获的原文与位置。

```json
{"file":"draw.py","language":"Python","ruleId":"paint","text":"return mark","range":{"byteOffset":{"start":36,"end":47}},"metaVariables":{"single":{"X":{"text":"mark","range":{"byteOffset":{"start":43,"end":47}}}}}}
```

`range.byteOffset` 从文件头的 0 开始，按 UTF-8 字节计数，左闭右开。`蓝` 占 3 字节，最后一次读取 `mark` 占用 `[43,47)`。换行或源码改变后应重新扫描。

```sh
source-flow decide draw.py --ast-grep argument_sources --capture X \
  --contract '{"boundary":"function"}' < after.ndjson
```

`decide` 读取磁盘文件，确保它与扫描版本一致。`--ast-grep` 选一项事实，`--capture X` 只查读取位置，省略时查整条匹配。这里显式限定在函数内，沿赋值查看常量 `8` 和形参 `x` 的参与情况。按输出的 `line` 对回输入，先看 `decision.reason`，再核对 `decision.answer.facts.argument_sources` 的证据。这个例子的 `comparison` 应为 `parameter-component`，因为 `8+x` 的每种展开都带有形参。`nodes` 中同时含有字面量和形参。只有某个分支可仅由字面量组成、另一分支出现形参时才会是 `mixed`，例如 `8 if day else x`。

## 2. 用两份扫描结果比较提交

假设旧版给 `mark` 赋常量 `8`，新版改成上面的表达式。用同一规则分别扫描两版，保存为 `before.ndjson` 和 `after.ndjson`，文件名均相对仓库根目录。示例比较最近一次提交与其父提交，多提交 PR 请把 `HEAD~1` 和 `HEAD` 换成实际扫描的基线与新版提交。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson \
  --capture X --facts argument_sources --contract '{"boundary":"function"}' \
  --format context-pages -- draw.py > pending.ndjson
```

`review` 从 Git 读取两版源码。按两边记录涉及的路径补全 `--` 后的文件列表。同一契约分别作用于两版，仅对本次查询生效。这个例子应该看到 `before` 一侧为 `literal-only`，`after` 一侧为 `parameter-component`。两者都是有条件的判断。只由字面量组成的值也可能受分支选择影响。要核对全部配对和 `needsReview`，去掉 `--format context-pages` 并将输出另存为完整 JSON 报告。

## 3. 交给人工或大模型复核

默认最多处理两侧合计 2,048 条记录、256 个文件路径和 8 MiB 源码。命令成功后逐页读取 `pending.ndjson` 的 `items`。把规则意图、两版位置和证据一起交给审查者，请其说明变化、核对调用方传入的值，并列出仍缺的条件。工具不会调用模型。

- `solved` 只表示所问事实已有完整答案。出现形参不能证明外部可控，还需看调用方、输入限制和实际可达路径。
- 遇到 `unknown`、无法精确定位到单个语法节点、暂不支持（`unsupported`）或预算耗尽（`exhausted`），保留原命中待审。输入过期时重扫，命令失败时检查标准错误并保留整批记录。
- 待审清单用于安排复核。不要据此自动拦截 PR，也不要把空清单当作通过证明。

## PR 中有暂时无法完整解析的文件

在记录检视中可选用 `--fragment-context`。若命中所属的顶层声明仍完整，工具会在原位置尝试恢复[局部上下文](../evaluation/quality/fragment_context.md)，以便模型复查。只将 `contextOnly` 提示用于导航和补充线索。原文件的错误、主事实和待复核状态均保留。
