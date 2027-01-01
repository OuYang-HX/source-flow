# 声明比例和偏移，核对实际结果

`guarded_range` 的 `selection="formula"` 检查可达输入上是否存在计算差异。约定为 `scale * x + offset`。用户提供输入域和预期的两个系数，省略 `minAllowed`、`maxAllowed`。预期结果在声明域中必须落在有符号 32 位整数范围内。

```python
from jstring import Inspector, Request

source = b"def scale(x):\n    if x < 0:\n        return 0\n    return x + 1\n"
term = b"return x + 1"
start = source.index(term)
policy = dict(selection="formula",minParameter=-5,maxParameter=5,scale=2,offset=1)
q = Request("paint.py",start,start+len(term),"guarded_range",policy)
f = Inspector({"paint.py":source}).decide(q).answer["facts"]["guarded_range"]
assert (f["reached"],f["mismatches"]) == (6,5)
assert f["firstMismatch"] == {"input":1,"expected":3,"actual":2}
```

选择完整的返回语句、Rust `return` 表达式或[已有的右值位置](range_locations.md)。按可达输入分段，对实际一次式与预期一次式之差求符号。`below`、`above` 分别表示低于、高于预期的输入数。完全一致时为 `absent`。有[调用方](range_callers.md)时预期公式中的 `x` 指入口形参，报告按路径和输入值的组合计数。

SQL 指定 `column`，选择形如 `SELECT x + x + 1 FROM palette` 的单个完整投影表达式。假设该列为非空 int4。只接受单表、单个投影和已支持的整数操作。多列依赖、未知函数、无法确认的算术或超限保留复核。没有执行查询或构建目标源码。

## 冻结练习

[计划](tile_formula_plan.md) · [采集摘要](results/tile_formula/checks.json) · [逐语法记录](results/tile_formula/layer.json) · [回归](../../tests/test_range_formula.py)

20 个手工模板分别用 11 种语法表达，校准和留出各 110 个。每组中 44 个不一致、44 个一致的判断均符合独立标签，22 个未知保护例均保留。Windows 与 Linux 得分摘要一致。总共从 220 条保留 132 条。仅涵盖 [CWE-682](https://cwe.mitre.org/data/definitions/682.html) 中显式给定比例与偏移的课堂情形，工具无法推断业务希望采用哪条公式。
