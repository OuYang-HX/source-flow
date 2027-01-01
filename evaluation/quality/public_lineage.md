# SQL 列来源的独立核对

使用 `sql_lineage` 对整条 SELECT 或 INSERT SELECT 请求结构化值依赖。目标是回答“这列写出的值读过哪些输入列”。输入是源码字节和精确范围，无需数据库、建表信息或项目编译。此查询默认关闭。

```python
from jstring import Inspector, Request

sql = b"INSERT INTO sheet(code) SELECT mix(a.x, a.y) FROM ink a"
request = Request("drawing.sql", 0, len(sql), "sql_lineage")
reply = Inspector({"drawing.sql": sql}).decide(request).to_dict()
if reply["reason"] == "solved":
    outputs = reply["answer"]["facts"]["sql_lineage"]["outputs"]
```

`code` 由 `ink.x` 与 `ink.y` 提供。每个输出提供 `label`、投影表达式区间 `expressions` 和源表、列区间 `sources`。无显式 INSERT 列表时，输出名只代表 SELECT 列标签，不能据此声称知道目标表列的真实名称。返回源码位置，结果不嵌入 SQL 或库表名。案例中对象、函数和常量均为绘图占位符。

## 语义边界

按 PostgreSQL 的[列别名与顺序](https://www.postgresql.org/docs/current/queries-table-expressions.html)和[投影](https://www.postgresql.org/docs/current/queries-select-lists.html)解释有效的普通标量查询。沿别名、非递归 CTE、派生表和 UNION 各臂按列位倒查。关系别名可覆盖列名前缀，剩余列名继承。显式命名输入的 [column_pass](column_pass.md) 共用这套绑定逻辑，仍要求输入边界完整。JOIN 多源列需要限定名。CASE 包含条件，调用计入实参读取。过滤、排序、分组、连接条件对行集的作用、函数内部和隐式状态均不在值依赖范围。没有输入列引用不能推出常量或可安全过滤。

0.110 拒绝未建模方言、模式限定表名、通配投影、无明确标签的表达式、歧义引用和需要目录的重命名。完整输出才给出成功结论。每句上限 256 KiB、4,096 个语法节点、8 个查询块，每块至多 8 个来源及 32 个输出。追踪深度 32、值节点 256、合并引用 2,048、最终引用 256。语法、预算和解析失败分别保留原因。

## 0.110 首次公共样本

固定 [SQLLineage 上游版本](https://github.com/reata/sqllineage/tree/adca5a3458486ac79bfbf1823b34438f556be2b2/tests/sql/column) 的 10 份列级 SELECT 测试、帮助文件和许可证。只用 Python AST 提取常量字符串和 `ColumnQualifierTuple` 断言中的限定端点。未导入或运行上游项目，未执行 SQL。清单、文件摘要、选择器与分组方法见[预登记](https://github.com/OuYang-HX/source-flow/blob/ef5e5ec94fb97288498f2a5fe3125ae167031770/evaluation/quality/public_lineage.py)。首次捕获遇到解析失败中止，随后[接受 invalid_source 状态](https://github.com/OuYang-HX/source-flow/compare/ef5e5ec94fb97288498f2a5fe3125ae167031770...39caa594a000f367b220b4c42a0861effd001a93)，仍走原有未知计数，分母和计分公式不变。

91 个函数共 121 处静态断言。13 处有装饰器或嵌套调用、2 处标签不完整、1 处需要额外配置，原样登记。其余 105 处按归一化 SQL 的摘要固定分组，重复文本保持同组。样本单位是断言位置，未按模板家族去重。ast-grep 0.51.4 定位唯一外层语句，比较去重后的来源表列到输出表列端点集合，忽略中间节点。

| 分组 | 定位 / 纳入 | 集合全对 | 集合有误 | 未知（含解析失败） | 已解边 TP / FP / FN | 未解预期边 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 校准 | 80 / 80 | 36 | 0 | 44（5） | 55 / 0 / 0 | 92 |
| 留出 | 25 / 25 | 11 | 0 | 14（1） | 17 / 0 / 0 | 21 |
| 总计 | 105 / 105 | 47 | 0 | 58（6） | 72 / 0 / 0 | 113 |

已解集合没有错边。以全部预期边计，只核实 72 / 185。未知不能当作阴性，不能用已解子集推断全体准确率。单次 Linux 观测，定位约 69.6 ms，逐条新建 Inspector 至端点摘要约 89.3 ms。未对性能做显著性推断。该对照验证列来源能力，不增加 CWE 覆盖数，也不直接修改待审队列。

## 复核

`python -m evaluation.quality.public_lineage` 从入库摘要、命中和答案重算全部计数，无需下载。要原样捕获，取上游固定提交，依照 [FILES](public_lineage.py) 将对应文件按基本文件名放进同一目录并准备固定版本 ast-grep，运行 `python -m evaluation.quality.public_lineage --fixtures DIR --capture NEW_DIR`。新目录必须不存在。仓内保留摘要与位置，不附上游源码。
