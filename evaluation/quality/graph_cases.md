# 坐标调用图盲测登记

在 public 根目录运行 `python3 -B evaluation/quality/graph_cases.py`。首次写入需要已有 results/graph_cases 目录。再次运行只对照已有登记，不覆盖。运行 `python3 -B -m unittest discover -s tests -p test_graph_cases.py` 检查内容和计数。

登记为 UTF-8 JSON 数组，70 题，其中 60 题计分，10 题保护。SHA-256 为 `425b26ec546b6b09caff070f44d280a67970e21a7776c9331414de9735ec95a9`。frozen() 读登记，fixtures() 从独立结构重建。各题为独立文件，文件名仅在题内有效。

entry 和 receiver 定位形参名，origin 定位入口形参名或字面量。所有区间以 source 的 UTF-8 字节为单位，从零起算，左闭右开。calls 从接收端逆序列出完整调用表达式，包含右括号。局部复制保持位置来源，交换按实参位置逆推。遇到字面量固定来源，继续枚举外层调用。按调用区间序列、origin 和 relation 比较多重集。entry 表示指定形参，other 表示另一入口形参，literal 表示首次遇到的字面量。guard 应弃答，省略 routes。

生成器只在写出文本时记录偏移，预期从构造表倒推。自测只检查登记、区间和预期统计，不解析或运行题目。
