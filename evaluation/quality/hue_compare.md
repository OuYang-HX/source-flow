# 逐输入核对比较条件

已有规则选中完整的 `if` 或 SQL `WHERE` 时，可以声明原始整数输入应满足的比较式。工具不猜测业务意图。下面的契约在闭区间 −12 到 15 内比较实际条件和 `x < 5`。

```json
{"property":"differs","operator":"<","threshold":5,"minParameter":-12,"maxParameter":15}
```

在 `condition_state` 中选择该契约。对于 SQL 还要指定 `"column":"x"`。可选运算符为 `<`、`<=`、`>`、`>=`、`==`、`!=`，阈值是有符号 32 位整数。

| 实际判断 | mismatches | 首个差异 |
| --- | ---: | --- |
| `x <= 4` | 0 | 无 |
| `x <= 5` | 1 | 5 应为假，实际为真 |
| `(x < 5 && x != 1) \|\| x == 9` | 2 | 1 应为真，实际为假 |

最后一行的真假数量与预期相同。将实际真值的分段在参考阈值处再切分，可找出具体哪些输入改变了结果。`firstMismatch` 给出原始 `input`、预期 `expected` 和实际 `actual`。SQL 的 `unknown` 是第三种真值，与布尔预期均不等。

只比较实际到达的输入。局部赋值和辅助函数可以改变被检查的表达式，契约仍针对入口输入。指定 `callers="locals"` 时按路径与输入组合计数，首个差异附带 `route`。没有输入到达、不能绑定或超预算时保留复核。`condition-state` 队列保留不一致和未知项，跨版本可用 [condition-change](../../docs/integer-change.zh.md)。

## 教学证据

[冻结计划](hue_compare_plan.md) · [手标卡片](hue_compare_cards.py) · [运行记录](results/hue_compare/checks.json) · [逐语法结果](results/hue_compare/layer.json) · [功能测试](../../tests/test_condition_difference.py)

20 张画图条件卡渲染为 11 种语法，按结构分开校准与留出。两组各 44 例不一致、44 例等价，全部与预期吻合，另各 22 例保留未知。ast-grep 的 220 个命中经契约过滤后保留 132 个，Linux 与 Windows 的评分摘要一致。这里仅模拟 [CWE-697](https://cwe.mitre.org/data/definitions/697.html) 中可通过整数契约验证的比较问题，未验证真实项目的业务前提、安全影响或泛化误报率。
