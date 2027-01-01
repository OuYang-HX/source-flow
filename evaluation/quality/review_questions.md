# 一条命中检查多个问题

同一个 `ruleId` 可以绑定一个旧式对象，或按顺序列出 1 到 8 个问题。可以选中不同捕获，混用完整匹配和捕获，或让同一位置使用多份契约。每个问题仍独立使用[已有的事实和队列](mixed_review.md)。

[绘图小例子](../../examples/strip_questions.py)复用一条实参记录。第一次检查只关心标记是否存在，第二次检查它是否与同次传入的长度对齐。[示例计划](../../examples/strip_questions.json)可直接给 `--plan` 使用。示例用合成的定位结果演示，实际接入时传入两个版本各自的 ast-grep 记录。

```sh
uv run --no-sync python -m examples.strip_questions
```

```text
2 records, 4 questions before pairing
0 needs review 0
1 needs review 1
```

## 读取结果

- `records` 按两版原始记录计数，仍受 `--max-records` 限制。`queries` 为展开后的两侧问题数。`summary.total` 为配对后的问题数，不代表独立命中数。例子中三者依次为 2、4、2。
- 多问题时，分组的 `fact` 标明问题类型。`questionIndex` 和 `rules` 一一对应，序号从 0 起。不同规则的同类问题可以共用一个组，顺序以计划中首次出现为准。组序号 `index` 只负责分页定位。
- 每个上下文条目的 `byteOffset` 是选择范围，`matchByteOffset` 是该侧完整匹配范围。用版本、规则、文件和完整范围可关联同处的不同问题。重复输入仍保留，范围不能充当唯一记录号。
- 独立队列只对本组生效，其他组的未决项不会被覆盖。不要将单个问题的暂缓当成整条命中已排除。
- 不启用多问题时输出不变。空数组、超过 8 个问题、重复配置、缺失或歧义捕获会整批报错。`X` 和 `$X` 指向同一捕获。每份计划仍最多 256 个规则名、64 个组和 256 KiB。
