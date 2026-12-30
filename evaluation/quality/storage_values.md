# 绘图练习中的 SQLite 写入类型

[SQLite 官方类型规则 §3](https://www.sqlite.org/datatype3.html#type_affinity) 给出了五种列亲和性对值的影响。[MITRE CWE-1478](https://cwe.mitre.org/data/definitions/1478.html) 的本地 5.1 定义（cwec_v5.1.xml，Base，Incomplete）涉及持久化机制的预期类型与可写入类型之间的差异。这里仅给教师提供写入一侧的条件事实。列亲和性不能代表业务要求。没有产品结论、告警分数或数据库执行证据。

## 约定和算法

调用 `jstring.storage_values.describe(file, node, "sql", contract)`。节点来自 UTF-8 源码的完整字面量选区。教师提供的契约示例为
`{"table":"dots","columns":{"x":"INTEGER","paint":"TEXT"},"write":"sqlite-ordinary-insert"}`。
columns 逐一列出本次全部目标列和解析后的亲和性，顺序任意。教师保证 SQL 合法且成功写入普通非 STRICT 表，排除虚拟表、视图、rowid 别名、生成列、触发器和其他改写。预测逻辑存储类，不讨论 REAL 在磁盘上的整数优化、约束、运行可达性、事务提交或后续读取。

仅接受一个 INSERT INTO、一个裸表名、显式无重复列清单与等宽单行 VALUES。按位置对应两份清单，再以 ASCII 小写键核对契约。序号从 1 开始。证据给出表、列和值的半开字节区间。比如 `INSERT INTO dots(paint,x) VALUES (7,'025');` 中首值是 INTEGER，按 TEXT 存储。第二值是 TEXT，按 INTEGER 存储。

| 输入 | BLOB | TEXT | INTEGER 或 NUMERIC | REAL |
|---|---|---|---|---|
| NULL | NULL | NULL | NULL | NULL |
| 十进制整数 | INTEGER | TEXT | INTEGER | REAL |
| 单引号十进制整数 | TEXT | TEXT | INTEGER | REAL |
| 单引号纯英文字母 | TEXT | TEXT | TEXT | TEXT |
| 其余支持的单引号文本 | TEXT | TEXT | 未知 | 未知 |

上限为语法树根结束偏移 8192 字节、32 列、ASCII 标识符 63 字符、字面量含引号 256 字符。整数只收可带负号的 1 至 19 位数字，绝对值小于 2 的 63 次方。字符串允许双写单引号，排除反斜线和 NUL。任一值超界、表达式、参数、注释、子查询、多行、附加子句、契约缺失或未建模转换均保守放弃整行。限额约束已解析节点上的查询，解析器本身耗时另计。

## 证据与复算

[原协议](results/storage_values/protocol.json) 在模块实现前单独写定输入、手工真值、分组、旧查询及计时办法，摘要固定在[回算程序](storage_values_exercises.py)。由同一执行者设计，属于受控练习。每个精确位要求表、列、序号、亲和性、输入和存储类一致。保护位要求不完整。原组均可选中。旧 state 和 sql_projection 在同区间回读，均不提供完整写入元组，不能据此认定其原有答案错误。

[首次结果](results/storage_values/first.json) 精确 7/8，保护 19/19。现场记录为 NULL 选区落在与 literal 等宽的 keyword_null，直接查父列表失败。统一将同范围子节点提升到 literal 后保留原协议和评分。[首次版本差异](results/storage_values/first.diff) 方向为当前到首次，可在隔离副本应用后调用 measure() 对照首次 rows 与 engine。首次和复测的 20 轮原组查询（含解析、旧查询与结果核对）分别约 108 和 134 毫秒，计时仅供参考。

[复测](results/storage_values/replay.json) 原组精确 8/8、保护 19/19。引擎冻结后另列[三列颜色矩阵](results/storage_values/matrix.json)，遍历六种列顺序、五种亲和性、六种值，精确 132/132、保护 48/48。两组均正反顺序一致。追加组合与修正后复测均属公开回归，不能外推为独立盲测或真实项目覆盖率。

在已安装工程依赖的项目根目录运行

```sh
python -B -m unittest discover -s tests -p test_storage_values.py
python -B -m evaluation.quality.storage_values_exercises
```

普通回算只用本地工程和存档，比较复测所有字段并排除计时。可选传入 ast-grep 可执行文件作为唯一参数，按 [grammar 校验器](../cwe/grammars.py) 设置 CWE_GRAMMARS 指向已校验的离线包目录。CLI 0.51.4 无内建 SQL，加载官方 @ast-grep/lang-sql 0.0.9 后验证[一条教学定位规则](results/storage_values/locator.yml)。[定位记录](results/storage_values/locator.json) 原组选中 24/27，其中精确 8 位、保护 16 位，另外三位分别为参数、表达式内部与 SELECT。规则只寻找 INSERT 下 VALUES 列表的直属字面量，没有契约或类型判定。所有练习仅作语法解析。
