# 绘图坐标的来源

从 draw 最后一条 return 读取的 z 出发，沿局部赋值、复制和调用逆向追踪。每遇到直接返回形参的函数，记录该形参对应的实参和调用区间，直到找到整数。按起源位置区分相同数值，分支两臂均可达。focus 用于检查给定位置能否影响结果。超出简单投影范围的题用 null 标记 routes。

所有区间均为 UTF-8 字节半开区间，形参编号从零开始。生成器边写入边记录位置，以结构计划维护来源。源码只作为文本。

登记摘要采用按键排序、无额外空白、保留非 ASCII 字符的 UTF-8 JSON 数组。输入排除 group 和 routes，标签保留 id、group 和 routes。在 public 目录运行 python -B -m unittest discover -s tests -p test_axis_cases.py 可核对登记。
