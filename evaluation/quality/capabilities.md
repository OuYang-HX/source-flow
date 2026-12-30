# 查询可用能力

运行 `source-flow capabilities` 获取一行 JSON，无需提供源码或 ast-grep 记录。
加 `--fact truth` 可按单个名称筛选所有事实列表和 PR 契约，决策原因仍完整保留。
筛选时，空列表表示该事实不在相应集合中。

- `facts` 列出查询名，可用于 `annotate --facts` 或 `decide --ast-grep`。后者每次选一个事实。
- `defaults` 区分 `inspect` 默认集、`review --units` 结构集和显式记录审查默认的空集。
  `bundles.all` 是标准集，`bundles.full` 另含专项查询。
- `reviewContracts` 仅列出 PR 显式记录支持的契约。每次选择一个事实和一个完整的示例对象，
  不要合并字段。可配合 `--match`、`--capture` 或 `--bindings` 使用，不适用于 `--units` 或持久缓存。
- `decide.requiresContract` 列出严格决策必须提供契约的事实。`decide.reasons` 列出决策原因。

例如，将与当前提交对应的 ast-grep 记录送入标准输入，匹配范围应恰好覆盖 Java 布尔表达式。

```sh
source-flow review --match --facts truth --contract '{"model":"java32"}'
```

目录不保证每种语言和节点都能求解。严格决策受分析预算限制，`solved` 仍需结合答案和假设解读，
不能单凭该状态断定目标可控或存在真实缺陷。
