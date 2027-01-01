# 合并各分支检查过的字段与数组项

`value_schema` 可以检查来自多份约束的组合要求。例如绘图工具约定必需一个笔触名，可追加纸面宽度，其他字段需要复核。

```json
{
  "index": 0,
  "schema": {
    "$defs": {
      "pen": {"required":["ink"],"properties":{"ink":{"type":"string"}}}
    },
    "$ref": "#/$defs/pen",
    "properties": {"width":{"type":"integer"}},
    "unevaluatedProperties": false
  }
}
```

`draw({ink:'blue',width:3})` 两个字段都通过检查。多加一个 `rim` 则保留。直接的 `additionalProperties` 只关注本层显式声明的属性。`unevaluatedProperties` 还会考虑同一对象上其他成功分支贡献的字段。从调用点取值、追踪辅助函数和局部别名仍沿用[原来的入口](ink_route.md)。

依据 [JSON Schema 2020-12 的未求值项规则](https://json-schema.org/draft/2020-12/json-schema-core#section-11)，每个位置单独收集成功结果，失败分支丢弃。外层需要这些信息时，`anyOf` 会汇总全部成功分支。数组可按 `prefixItems`、`items`、成功匹配 `contains` 的位置和 `unevaluatedItems` 一起判定。无此要求时仍可在找到一个满足条件的 `anyOf` 分支后停止。

本地 `$ref` 使用[指针](https://www.rfc-editor.org/rfc/rfc6901#section-4)在同一份契约内查找子模式。允许 `$defs`、已支持的属性和组合子模式等位置，解析 `~1` 与 `~0`。外部资源、百分号转义、动态引用、循环、非模式位置及超限保持未知。不会读取外部文件或访问网络。报告使用位置和匿名编号，保留原始契约的摘要。深度上限 24，节点上限 512，求解共用 32,768 步。重复引用不会先展开成多份树。

## [原样重跑的公开对照](shape_coverage_plan.md)

[测试集](https://github.com/json-schema-org/JSON-Schema-Test-Suite/tree/245a45abc90190c0bff04d97e6d2b541b4bb9f12/tests/draft2020-12)按同一顺序编码成两种语言的源字面量。每种语言 763 个有效、537 个不符合契约。22 个无法编码的断言仍算未知并保留。该对照包含已见题，不能当作盲测或实际缺陷检出率。

| 源码 | 正确 | 未知 | 有效但仍送审 | 不符合却移除 | 错答 |
| --- | ---: | ---: | ---: | ---: | ---: |
| JavaScript | 840 → 1029 | 460 → 271 | 247 → 144 | 0 | 0 |
| Python | 844 → 1033 | 456 → 267 | 245 → 142 | 0 | 0 |

[Linux](results/shape_coverage/public.json)两组约 313、289 ms，[Windows](results/shape_coverage/windows/public.json)约 715、675 ms。计时包含生成源码、检视指定位置和队列决策，不含定位。单轮测量只作量级参考。两端逐项标签、结论及队列相同，各有 189 项由未知变为正确，未丢失旧的正确结论。[Linux 差异](results/shape_coverage/delta.json)与 [Windows 差异](results/shape_coverage/windows/delta.json)也都保留原 300 个教学位置。

```sh
python -m evaluation.quality.shape_delta suite.zip dist/shape-coverage \
  --prior evaluation/quality/results/shape_equality/public.json
```
