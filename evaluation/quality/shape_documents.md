# 在输入文档内解析结构契约

当 `value_schema` 的根明确写出 `"$schema":"https://json-schema.org/draft/2020-12/schema"` 时，可以使用同文档的资源和锚点。例子中的每一页可含更小的子页，宽度要求对所有子页生效。

```json
{
  "index": 0,
  "schema": {
    "$schema":"https://json-schema.org/draft/2020-12/schema",
    "$anchor":"page",
    "type":"object",
    "properties":{
      "width":{"type":"integer","minimum":1},
      "child":{"$ref":"#page"}
    }
  }
}
```

`draw({width:2, child:{width:0}})` 会留队。若两层宽度均为正，且其余条件也成立，该题可以排除。省略方言时仍按[原来的有界指针](shape_coverage.md)处理。

- 先登记有模式语义的位置，再解析引用。[资源和锚点](https://json-schema.org/draft/2020-12/json-schema-core#section-8.2)按所在资源分组。只接受有限的 HTTP(S) 标识和相对路径语法。按输入内的标识匹配，全程不取外部文件，不发送网络请求。`const` 等数据内的键不参加登记。
- 片段按 [RFC 6901](https://www.rfc-editor.org/rfc/rfc6901.html#section-6) 先做一次严格 UTF-8 百分号解码再拆指针。`$dynamicRef` 初始目标为动态锚点时，按[外层到内层](https://json-schema.org/draft/2020-12/json-schema-core#section-8.2.3.2)查找匹配的动态声明。进入兄弟分支时恢复作用域。
- 对所有可能原地求值的边检查环，包括动态目标。每一轮必须进入子值。单文档最多 64 个资源，原地链深最多 24，动态跨资源栈最多 128 层。仍受 512 节点、32768 求值步骤等预算约束。重复声明、缺失目标、无法证实下降或超限时保留。
- 证据只给出资源、锚点、属性等的局部编号。否定结论用匿名图重新求值。标识、字段名和字符串值均不进入模型页。

## [固定公开对照](shape_documents_plan.md)

同一份 [JSON Schema 测试集](https://github.com/json-schema-org/JSON-Schema-Test-Suite/tree/245a45abc90190c0bff04d97e6d2b541b4bb9f12/tests/draft2020-12)中 46 个文件共 1300 个断言。两端逐项相同，保留全部 537 个无效输入，无错答、漏留或丢失旧答案。未知包含 22 个受原输入编码限制的断言。300 个课堂位置没有退步。

| 源码入口 | 正确判断 | 未知 | 有效仍留队 | [Linux](results/shape_documents/public.json) | [Windows](results/shape_documents/windows/public.json) |
| --- | ---: | ---: | ---: | ---: | ---: |
| JS | 1109 → 1195 | 191 → 105 | 99 → 55 | 417 ms | 857 ms |
| Python | 1113 → 1199 | 187 → 101 | 97 → 53 | 364 ms | 774 ms |

相对[上一批](shape_patterns.md)单次采集，Linux 约增加 61、41 ms，Windows 约增加 102、112 ms。断言逐一独立检视，包含重建契约和队列回放。这是公开结构回归结果，不用于推算真实项目误报率或 CWE 覆盖。
