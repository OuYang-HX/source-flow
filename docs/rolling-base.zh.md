# 连续审查时更新基线

同一进程依次审查多个 PR 时，可在基线变动后传入新的完整源码映射。省略的路径会被删除。下面以第一个 PR 合入后的快照 `merged` 作为第二次审查的基线。

```python
from jstring.review import PreparedBase, review

base = PreparedBase(before, incremental_syntax=True)
first = review(before, head, prepared_base=base, incremental_syntax=True)
base = base.updated(merged)
second = review(merged, next_head, prepared_base=base, incremental_syntax=True)
```

路径用普通 `str`，内容用普通 `bytes`。每版最多 512 个文件，源码和 UTF-8 路径合计最多 4 MiB。新对象沿用解析设置，重新推断头文件语言，复用未变的语法树和完整的函数清单（最多 4096 个单元）。旧对象仍可独立使用。每次审查重新建立所需的符号索引和分析结果。源码或解析设置不匹配时，`review` 按普通流程解析。

主要审查匹配记录时，可用 `PreparedBase(before, records_only=True)` 跳过清单预建。后续更新沿用该设置，按函数审查时会在当次调用中计算清单。
