# 沿用 ast-grep 捕获的实参

如果规则已经是 `emit($LAYER, $SHADE)`，给 [review 计划](review_questions.md)指定 `"capture":"SHADE"` 和 `"selection":"capture"`。范围分析会从捕获位置推导所属调用和实参序号。此时不用再指定 `argument`。若选择的是整个调用，仍然使用 `"selection":"argument"` 和一个从零起算的序号。

- [规则](../../examples/shade_capture.yml)和[可直接使用的计划](../../examples/shade_capture.json)
- [前后版本和扫描入口](../../examples/shade_capture.py)
- [十种语法的选区核对](../../tests/test_range_capture.py)

在项目根目录、已安装依赖和 ast-grep 的环境中运行 `python -m examples.shade_capture`。可用 `AST_GREP` 指定可执行文件。示例会把两个版本依次写入临时目录，只调用扫描器。

两个版本都捕获 `next(x)`。前一版在调用方拒绝大于 6 的输入，后一版只拒绝大于 7 的输入。辅助函数加一后，后一版的 9 个可达输入中有 1 个超过允许上界。规则和命中行没有变化。

`argumentIndex` 和 `callSite` 是从当版源码解析的证据。队列验证选区恰好等于该实参，并重放[调用方路径](range_callers.md)和[辅助函数](range_helpers.md)。仅选中实参的一部分、变长参数、无法解释的其他参数或非独立调用都会留待复核。
