# 布尔列能否改变 CASE 的文本、长度或格式

考虑 `SELECT CASE WHEN lit OR NOT lit THEN '蓝' ELSE '灰' END FROM panel;`，选区为整个 `CASE … END`。当布尔列不为空时，结果固定。当输入还包含 NULL 时，结果可能变为灰。两个值长度相同。按 `sql-text`、`sql-length` 和观察蓝字奇偶的 `sql-structure` 依次得到 `changes`、`stable`、`changes`。两次变化的原始见证均为行 0 与行 2。

```python
from jstring import Inspector, Request

sql = "SELECT CASE WHEN lit OR NOT lit THEN '蓝' ELSE '灰' END FROM panel;"
lo, hi = sql.encode().index(b'CASE'), sql.encode().index(b' END') + 4
def ask(model, **options):
    return Request("paint.sql", lo, hi, "input_influence",
                   dict(model=model, nulls="possible", mask=1, **options))

results = Inspector({"paint.sql": sql}).decide_many([
    ask("sql-text"), ask("sql-length"),
    ask("sql-structure", check="dfa", alphabet="蓝", initial=0,
        accepting="01", transitions=[[1,0], [0,1]]),
])
```

`mask` 低位选择第一列，各列按条件中的首次出现排序。行号按最后一列最快变化排列，每列为 FALSE、TRUE，`nulls="possible"` 时再加 NULL。模型共享输入划分。对每一布尔赋值只使用第一个条件为真的结果，后续条件继续在剩余行上计算。即使列在嵌套分支中再次出现，取值也必须一致。未给定非空约束时建议使用 `possible`。列之间额外的相关性需要另行确认。

目前限 PostgreSQL 18 的单表单投影、显式 ELSE、普通文本、内置布尔运算，允许多个 WHEN 和结果中的嵌套 CASE。标准字符串按 Unicode 码点比较，不推断排序规则。表达式外的过滤条件、运算符重载、未知函数、隐含转换等超出本模型。最多 16 列、65,536 个赋值、32 个 WHEN、12 层 CASE，16 KiB、1,024 个语法节点。缺少信息或超限留在队列。实现只读源码。

## 教学习题

[登记与语义依据](case_ribbons_plan.md)列出假设和对照。[原始记录摘要](results/case_ribbons/checks.json)可用 `python -m evaluation.quality.case_ribbons_study` 离线核对。下表使用同一批可空输入的格式变化标签。

| 判定 | TP | FP | FN | TN | 另计未知 | 保留量 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 文字变化 | 40 | 40 | 0 | 0 | 40 | 120 |
| 格式变化，误设非空 | 20 | 0 | 20 | 40 | 40 | 60 |
| 格式变化，允许空值 | 40 | 0 | 0 | 40 | 40 | 80 |

校准和留出各有 20 正、20 负和 20 个保护问题。错误非空假设的 20 个漏报全在只有 NULL 才能选到另一结果的留出组。三种判定在 80 个常规问题上的实际见证均符合各自约定，40 个保护问题均保留。定位 120/120，没有其他未标位置。Linux 单轮定位约 79 ms，检视约 111 ms，对照求解另计 42 ms。材料为复用的绘图例子，不能外推到真实检出率。

同一批 120 组题意现有 [七种过程语法](ribbons.md)、[另外三种过程语法](native_ribbons_fixed.md)和 SQL 的分别记录。按修正后的定位结果相加，共 1,720 个候选。按格式影响保留 1,280 个，其中 440 个可改变、440 个未知和 400 个未标。这里只汇总队列条数，题目在语言间相关，不能视作独立样本。
