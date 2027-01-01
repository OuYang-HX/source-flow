# 已知整数分布时估算 SQL 索引范围

`sql_indexes` 的 `ordered-prefix` 只看前缀。要比较行数，可使用 `ordered-range`，选中最终 `FROM` 后面的表名标识符。只解析文本，不连库。

```python
from jstring import Inspector, Request

sql = (b"CREATE TABLE sheet (tile INT NOT NULL, ink INT NOT NULL); "
       b"CREATE INDEX outline ON sheet (tile, ink); "
       b"SELECT * FROM sheet WHERE tile = 3 OR tile >= 3;")
start = sql.rindex(b"sheet")
contract = {"access": "ordered-range", "minKey": 0, "maxKey": 9,
            "rowsPerTuple": 10, "maximumRows": 700}
request = Request("sheet.sql", start, start + 5, "sql_indexes", contract)
print(Inspector({"sheet.sql": sql}).decide(request).to_dict())
```

两列分别取 0 至 9，所有组合各有 10 行。表内共 1000 行。首支访问 100 行，次支访问 700 行，首支全部落在次支内。`visits` 为 800，`rows` 为 700。阈值只比较 `rows`，与上限相等时返回 `within-limit`。

## 计算规则

1. 声明单表、全部列为非空 INT、恰好一个显式有序索引及一个 `SELECT * FROM … WHERE …`。使用已有的前缀分析，合取求交，析取保留每条可行支。列名须不带限定。允许 `=`、`<`、`<=`、`>`、`>=` 与非负十进制整数字面量。复杂分组请明确写括号。
2. 各列取值覆盖同一个闭区间。`minKey`、`maxKey` 为有符号 32 位整数，`rowsPerTuple` 为正整数。调用方须确认完整笛卡尔积和固定重复数的前提。数据分布与唯一索引冲突、存在无法约束首键的可行支或缺少明确索引时保留未决。
3. 按索引顺序取连续等值前缀，再取至多一个范围。按列宽计算区间序号。第一个范围后的过滤条件通常不缩减扫描量。若一支在声明域内没有解，则跳过。相同或重叠的区间合并后再计算不重复的扫描行数。`scanRanges` 为排序后从零开始的半开行序号区间。
4. 算法不枚举表行。至多 48 个比较、32 条分支，源码最多 16 KiB 和 4096 个语法节点。行数或访问次数超过精确 JSON 整数范围时返回 `exhausted`。

这是明确前提下的索引访问模型。统计信息、优化器选择、物理 I/O、结果集行数与实际延迟均无法据此确定。普通业务表常不满足完整均匀分布前提。
