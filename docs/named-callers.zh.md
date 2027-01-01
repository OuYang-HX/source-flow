# 对指定来源按名称倒查

如果你能确认直接调用保留声明名，不涉及动态分派、间接调用或别名，可以在 `argument_sources` 的快照契约里加 `callerIndex`。旧接口默认仍构建完整反向调用索引。只在确实追到形参时建立目录。

```python
from jstring import Inspector, Request

file = "art.py"
data = b"def draw(x): return mark(x)\ndef page(): return draw(7)\n"
offset = data.index(b"mark(x)") + len(b"mark(")
options = dict(boundary="snapshot", returns="expressions", selection="argument",
               resolution="direct-names", callerIndex="by-name")
view = Inspector({file: data})
answer = view.decide(Request(file, offset, offset+1, "argument_sources", options))
```

上例有两个调用。只有 `draw(7)` 可能是 `draw` 的上游。它仍须通过原有的作用域、签名和实参检查。选区本身只依赖写在源码里的整数 7。没有已知调用者的形参保持开放。这个结论只描述传入快照内的数据组成，不能证明外部可控性或某条路径一定执行。

## 代价与失效

- 遍历相关语法组中的所有文件，收集直接调用位置。小组用普通语法遍历。超过 768 个语法节点时使用 [Tree-sitter 查询](https://tree-sitter.github.io/py-tree-sitter/classes/tree_sitter.QueryCursor.html)，按文件路径、源码位置和嵌套顺序还原确定顺序。只缓存语法查询和当前快照的调用目录。`Inspector.updated` 重新建立当前版本的目录和符号环境。
- 使用与原索引一致的 Python NFKC 和 Rust NFC、原始标识符归一化。可能改名的导入、未知或含转义的调用名都要检查。遇到不能排除的候选、无效文件或不完整的语法查询时返回未决。此保护措施不能替代调用方对契约前提的确认。可见导入多的工程可能需要额外检查或保留更多未决。
- 默认同一语法组最多 2,048 个文件、200,000 个语法节点。仅同时使用 `java_index="declarations"` 或 CLI 的 `--java-index declarations` 及此选项时，Java 目录的总节点预算为 2,000,000，单文件仍为 200,000。声明索引有独立上限。
- 每组最多收集 32,768 处调用。每个问题沿各层最多核对 4,096 处不同候选。图的深度、节点、证据和工作量仍有[独立限制](caller-components.zh.md)。位置超限、目录不完整、同名但无法绑定都不能输出部分证明。

`callerSearch.sites` 是所在组的调用数，未建成目录时为 `null`。`candidates` 是此问实际核对的候选数，`names` 是查过的不同声明拼写数。计数包括缓存命中，不表示 CPU 次数。若某处未能绑定，计数只反映已完成的部分。`unresolvedSites` 为 `null`，因为没有对全组的解析失败次数计数。模型摘要保留工作量和适用前提，待审策略不变。

适用 Java、Python、Go、C、C++、Rust、JavaScript、TypeScript、TSX 和 ArkTS 的已有直接调用子集。SQLite 查询使用自己的事实模型。
