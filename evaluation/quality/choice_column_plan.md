# 同一批有限选择的 SQL 投影

沿用[已登记的 48 道题](dial_choice_plan.md)，不更改两组角色、12 行输入、
校准与留出的划分、标签、允许元组或比对方式。按[单源 SQL 适配](choice_column_sources.py)
重写中间赋值为有序 CTE，条件更新为 CASE，提前退出为行过滤，绑定列显式给出。
假定每次传入一行非空整数，选择整条语句。只解析文本，无数据库连接或执行。
不把这些同源变换计为额外独立题。用
`python -m evaluation.quality.choice_column_study --capture NEW` 采集。
