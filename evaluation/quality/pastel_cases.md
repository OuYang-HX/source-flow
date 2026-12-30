# Pastel 绘画练习

在 public 下执行 `python3 evaluation/quality/pastel_cases.py` 重建登记，执行
`python3 tests/test_pastel_cases.py` 核验。使用 Python 3.10 以上标准库。
题面仅为静态文本，生成和验证过程均不执行题面。

`frozen()` 按语言和编号返回记录。所有区间均为 UTF-8 字节半开区间。
普通题从叶子形参沿调用关系回推外层实参槽位，再按 FF、FT、TF、TT
遍历计划，以票的声明顺序记录出口状态。测试用相反方向逐层传递参数值复核。
保护题超出直接转发范围，真值留空。

登记使用保留顺序的两个对象数组。输入去除 group 和 rows，标签仅保留
id、group 和 rows。各自使用 JSON 键排序、两空格缩进、保留 Unicode、
末尾单个换行的 UTF-8 字节计算 SHA-256。
