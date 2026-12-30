# 笔画次数独立确认组

Python 和 C 各有 48 道计分题及 6 道保护题。每个输入是独立的课堂片段。仅静态读取，不执行。直接调用 ink() 记一笔，只计所选表达式。所有回调正常返回且无副作用。入口布尔量独立，int 标注的判断参数也仅取 0 和 1。保护题中显式赋值按语言语义更新，choose 的布尔返回值独立。mark 的定义期副作用不计入函数体。C 使用标准环境，无外加宏。

questions() 中每行计划依次给出条件与笔数、从零开始的入选编号、手写真值下界与上界、阈值。互补条件只取其中一路，独立条件可同时成立或不成立。不同声明沿用相同计划。保护题各自手填边界。样本包含完整题面与真值，SHA-256 按原始文件字节计算，运行时同时核对生成内容。

collect(Inspector, path) 写入指定 JSON 文件，score(path) 回读。total 和 correct 仅统计计分题。计分要求完整、十进制字符串边界准确、阈值关系正确，且 call 证据的文件、行、UTF-8 半开区间与选区逐一相符，顺序不限。guards 与 guard_failures 单独统计保护题。保护题允许明确返回不完整与 unknown，拒绝收窄可行区间、错误阈值结论和无有效响应。unsafe 跨两部分累计有错误确定阈值结论或过窄边界的题数。

在交付根目录执行 `PYTHONPATH=public ../../src/.venv/bin/python -B -m unittest discover -s public/tests -p test_totals_confirmation.py`。测试仅使用桩和手写结果。
