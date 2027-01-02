# 让模型从命中位置逐跳回看来源

给 `source-flow review` 增加 `--explain-origins` 和 `--format context-pages`，即可在待复核项里按访问顺序附上实参、定义、调用和返回位置。无需重新运行定位器。选项也支持 `--format context` 和 `--plan`。只有上下文投影使用这个选项，完整报告保留原始证据结构。

## 一次只改调用方的 PR

安装 ast-grep 并将 `ast-grep` 放在 PATH 内，或把 `AST_GREP` 设为可执行文件路径。在仓库根目录执行下列命令。

```sh
uv run --no-sync python -m examples.origin_review
```

示例用[这条规则](../examples/linked_caption.yml)在 `Palette.java` 找到一个标题实参。两处调用方都经过同一段转发代码，PR 只改了 `Board.java` 第 3 行。规则仅扫描基线的观察文件，增量复用这条未变的命中，再用两版各自的源码求解。按[检视计划](../examples/linked_caption.json)对齐调用后，第一条路径指向第 3 行。第 2 行调用保留为另一条路径。

| 从哪里回看 | 跳转依据 |
| --- | --- |
| `Palette.java` 第 3 行 | 选中的调用表达式 |
| `Labels.java` 第 1 行 | 辅助函数声明、返回表达式和返回值依赖的形参 |
| `Palette.java` 第 3 行 | 对应实参及其上游形参 |
| `Board.java` 第 3 行 | 发生变化的调用及提供该实参的文字位置 |

## 怎么接到现有流程

用单规则 `jstring.review_context` 或多规则 `jstring.review_plan` 都可以在已有报告上直接调用 `context_json(report, explain_origins=True)` 或 `context_pages(report, explain_origins=True)`。调用不会改变报告或队列。默认关闭，已有流水线输出保持不变。

对 `before`、`after` 各自读取 `facts[分析名].originPaths`。每条 `paths` 中的 `hops` 从观察点向上游排列。`file` 是仓库相对路径，`line` 从 1 开始，`byteOffset` 是该侧源码的 UTF-8 字节半开区间。`role` 表明这是哪一步。`index` 是位置下标，`invocation` 区分调用实例。按侧和文件取用位置，不能把两个提交的偏移混在一起。

- `structural` 适用于 `argument_sources`、`argument_dependency`、`argument_policy`、`argument_language`、`argument_transfer` 中有相应节点或位置记录的结果。路径说明语法依赖，可能经过相互排斥的分支。不能把不同路径合并成一次执行。`changedCaller` 仅标出与配对差异的首个调用见证相交的路径。
- `witness` 用于 [`optional_value`](optional-value.zh.md)。按是否缺失和来源编号分组，每组展示一个确实到达调用的输入组合，缺失组排在前面。`row` 是组合编号，`rowsInGroup` 是组内组合数量。一次调用的实参和形参在同一组内还原。
- `partial` 只保留已知步骤，`unknown` 或 `unverified` 表示没有足够的可核对证据。保留原有复核结论。

每侧每项最多展示 4 条，每条最多 14 跳。`omitted` 是未展示的路径或见证组数量。`atLeast` 表示下界。若一条路径较长，`gapAfter` 给出保留的开头跳数，`omittedHops` 给出中间省略跳数。空间不足时先删低优先级路径并标注 `byteLimited`。连摘要都放不下时可省去整个 `originPaths`。分页外层的 `omitted` 仍然只统计待复核项。

路径字段不包含源码、标识符、文字值和调用哈希。文件名和行号仍会暴露目录结构。示例只写本地标准输出，不访问任何模型服务。
