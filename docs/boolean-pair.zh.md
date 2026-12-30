# 比较两版画图条件

给两个快照各选一条完整的 `boolean_outcomes` 表达式。选区是 UTF-8 字节半开区间。
只解析源码，不运行目标程序。

```python
from jstring import Inspector, Request
from jstring.boolean_pair import compare

def drawing(expr):
    source = f"function draw(a,b) {{ return {expr}; }}"
    start = source.encode().index(expr.encode())
    return Inspector({"dots.js": source}), Request(
        "dots.js", start, start + len(expr.encode()), "boolean_outcomes")

result = compare(drawing("a && b"), drawing("a || b"), contract={"inputs": "parameters"})
assert result["different"] == 2
assert result["first"] == {"inputs": [False, True], "before": False, "after": True}
```

两侧 Request 的 contract 可省略，填入时必须与共享契约相同。

- `{"inputs":"parameters"}` 表示调用者确认按声明位置对应，允许改名，形参数目必须一致。
- `{"inputs":[{"name":"ink","nullable":true},{"name":"fill","nullable":false}]}` 按名单顺序建域，按名字对齐。SQL 必须显式列全两边读取的列，遵循 PostgreSQL 未加引号的列名规则，禁止按首次读取顺序推导。普通函数须列全形参，允许声明顺序变化，所有 nullable 必须为 false。

沿用单条查询的表达式限制，假定入口参数或列是独立布尔量，SQL 使用内建运算符且关闭 transform_null_equals。最多 16 个输入、65536 行，末项变化最快，依次为 false、true 和允许时的 null。

成功时 complete 为 true，verdict 为 equal 或 different。rows 是总行数，same 和 different 按三值结果计数，whereChanged 仅计 TRUE 与非 TRUE 互变的行。first 给出首个三值差异，相同则为 null。结果不含位图、名称和源码。

失败时 complete 为 false，verdict 为 unknown，计数与 first 均为 null。reason 使用单条决策的原因码，side 指明首个失败环节 contract、before、after 或 pair。超预算或无法对齐时不能据此断言相等。

## 直接比较 PR 中成对的命中记录

沿用[记录输入](pr-guide.zh.md)，两侧分别捕获整个返回表达式。将下列选项加到 `source-flow review` 命令。`--pair-by-context` 可用于表达式已经编辑、外围仍完全一致的单一选区。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson --capture X \
  --facts boolean_outcomes --contract '{"inputs":"parameters"}' \
  --pair-by-context --align-boolean-inputs -- dots.js
```

对应 Python 接口是 `review(..., align_boolean_inputs=True)`。两侧普通函数使用各自声明顺序。前提是审查者确认两侧第 i 个形参含义一致。SQL 使用 `{"inputs":"columns","nulls":"possible"}` 或 `{"inputs":"columns","nulls":"absent"}`，两版单表名、位置种类和所用列名集合必须一致。SQL 按规范化列名对应，首个见证按旧版首次读取顺序排列。两边都假设名称对应同一张表、同一组列，无法从语法确认真实数据库中的绑定。

条目中的 `booleanDelta` 给出 `verdict`、`rows`、`same`、`different` 与 `whereChanged`。两种非真结果之间的变化会计入 `different`，不会计入 `whereChanged`。只有完整报告显式要求 `--include-values` 才给 `first`。模型上下文只保留结论和数量。两侧不能配对、存在源错误、输入轴不一致或耗尽预算时保留未知。已有的 `needsReview` 判定不变。

两边共用内部上限，最多 4096 次读取、8,388,608 行位图和 65,536 个保留 SQL 语法节点的计费额度。局部求解仍受每次最多 65,536 行的约束。没有给出对齐选项时不保留这些位图。
