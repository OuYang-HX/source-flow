# 数学精确值和每步舍入值

选中一次画图调用，比较第一个位置的绝对误差是否严格大于十进制容差。按调用方明确约定的统一格式逐步舍入到最近数，中点取偶数，禁止隐含精度、融合、重新结合和非正常退出。[手标](precision_cards.py)、[语法适配](precision_sources.py)与[独立参考](precision_oracle.py)先于实现冻结。后者用十进制有理数做数学运算，普通浮点及存储转换生成候选，再独立检查相邻值间的有理中点。对比最终判断及每个字面量、运算和原样返回助手的本次舍入方向及累计误差方向。

每种格式每种语法有 14 道校准题和 14 道留出题。每区各 6 个保留、5 个排除及 3 个保护。相同语法和代码的两个容差留在同一区。binary64 覆盖十种过程语法，binary32 覆盖 Java、Go、C、C++ 和 Rust。合计 420 个选点，未选调用保留。`python -m evaluation.quality.precision_study --capture NEW`。

[公开转换对照](public_decimals.py)采用 [CPython v3.12.8 数据文件](https://github.com/python/cpython/blob/v3.12.8/Lib/test/floating_points.txt)，校验原始字节后按行保留所有 1016 条记录，1013 个不同拼写。仅借用数据，不复刻原来的往返测试。比较数学舍入与宿主 binary64 数值，并在 Python 语法的独立调用中复核零容差及误差方向。按数值相等处理两个零。用 `python -m evaluation.quality.public_decimals PATH`，不执行目标代码。公开对照不加入 CWE 分母。
