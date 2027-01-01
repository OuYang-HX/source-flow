# 通过投影查询浮点误差

沿用[原有手标与独立数学解释](precision_plan.md)，不增加逻辑题。将 28 个算式及容差组合分别表示为 PostgreSQL 的 `real` 和 `double precision`，通过两层 CTE 投影到外层。只分析显式转换后的浮点值，保持每次运算及原样转换的舍入方向和全程误差判据。普通 `numeric` 不推断为浮点。假定内置类型、运算符和规定的就近取偶舍入。不会连接或执行数据库。

`python -m evaluation.quality.precision_sql_study --capture NEW` 选完整外层语句。保留所有未标注内层语句和未知项。校准、留出各 28 个选点，每区 12 个保留、10 个排除、6 个保护。
