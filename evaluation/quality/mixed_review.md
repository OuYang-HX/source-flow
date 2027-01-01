# 多规则 PR 检视

同一组 ast-grep 命中可以问不同的问题。`review --plan` 可为每条规则指定[一个或多个问题](review_questions.md)。每个问题绑定完整匹配或单个捕获、一个事实、可选的契约和专用队列。可以先运行[两条规则的 Java 演示](../../examples/planned_review.py)。每版仅调用一次 ast-grep。目标源码只作为文本输入。

```sh
python -m examples.planned_review
```

[规则文件](../../examples/plan.yml)中 `ui-caption` 选中参数 `TITLE`，问只改变 `ink` 能否改变显示文字。三个位置暂缓一个，留下一个阳性和一个未知。`draw-row` 取完整调用，问标记原文是否出现在标为 `front` 的一行。旧版只在背面，新版正面也收到该参数，保留复核。两组分别应用[配置](../../examples/plan.json)中的队列，不混用证据。

已有定位结果时，在目标 Git 仓库中使用以下形式。

```sh
source-flow review --base HEAD~1 --head HEAD --before before.ndjson --after after.ndjson \
  --plan plan.json --format context-pages --stats -- Palette.java
```

也可以直接用 Python。`before` 和 `after` 是相对路径到源码字节的映射。`plan` 是以规则名为键的字典。

```python
from jstring.review_plan import review_rules, context_pages
batch = review_rules(before, after, new_hits, before_records=old_hits, plan=plan)
for page in context_pages(batch):
    consume(page)
```

## 契约与输出

- 每个问题必须指定 `"match": true` 或 `"capture": "X"` 之一，再用 `fact` 选择一个事实。查看 `source-flow capabilities --fact argument_transfer` 获取字段和样例。契约和队列只在对应规则下声明。CLI 不再同时接收全局事实、契约、队列或跨版对齐参数。
- 记录缺少配置、范围与文件不一致或有重复 JSON 键时整批报错，避免悄悄丢弃命中。缺席的规则列在 `unusedRules`。两侧合计默认 2,048 条记录，配置文件最多 256 KiB、256 个规则名和 64 个不同问题。
- 同一对快照只准备一次语法树。相同事实、契约、队列的命中共享一个分组，组内按文件与精确范围复用契约判定。每条记录仍保留原规则名和选择范围。普通配对、映射、源文件错误和条件性结论的判断继续由已有检视器完成。
- 默认报告的 `records` 是两侧输入条数，`summary.total` 是配对后的条数。`groups[].report` 是普通检视报告。队列只在上下文输出时生效。`context` 为每个问题留出空间，检查每组的 `context.omitted`。`context-pages` 按组逐页输出，`group.index` 从零开始，组内的 `context.offset` 独立计数。每页受同一字节上限约束。
- 只提供一个版本时可省略 `--base` 和 `--before`。只有两侧记录齐全才有消失位置的证据。请一并提供问题涉及的辅助文件。

## 固定练习

[测量协议](mixed_review_plan.md)采用相同两版的 34 个文件，八条规则。计时包含检视和结果对象构造，不含 Git、定位、JSON 序列化和验收。每项先热身，再交替顺序取三次中位数，单位为毫秒。

| 记录 | Linux 逐规则 | Linux 合并 | Windows 逐规则 | Windows 合并 |
| --- | ---: | ---: | ---: | ---: |
| 160 条重复选择，一个问题 | 44.10 | 13.59 | 74.37 | 20.91 |
| 64 条分散选择，四个问题 | 29.19 | 21.24 | 57.17 | 41.58 |

[Linux](results/mixed_review/linux.json)和[Windows](results/mixed_review/windows.json)的逐规则结果摘要相同，每一轮均核对基线和批量报告。仍有 64 和 24 条记录没有可靠的跨版本配对。该实验测量批处理开销，没有把未配对项当成解决的告警。执行 `python -m evaluation.quality.mixed_review_study` 查看中位数，用 `--capture new.json` 在新的输出文件上重测。
