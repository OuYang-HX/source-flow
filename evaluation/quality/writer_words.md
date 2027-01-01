# 同一份写入顺序可以回答不同问题

[直接写入](caption_write.md)的来源图可用于 `argument_language` 和 `argument_transfer`。两者同样需要显式给出 `"storage":"accumulators","writes":"local"`。

同一段文字被追加两次，改变输入会改变结果文本。若只关心某个字符的出现次数是否为奇数，两次相同的追加总是贡献偶数次。将两个读取当作互不相关的未知量会得到错误答案。辅助函数的实际写入顺序、被保存的旧文字以及同一形参出现多次的关联都要保留。还可以检查指定参数只在另一个实参符合目的地条件时能否传到选中位置。参见[实参和队列示例](../../tests/test_writer_words.py)。

## [288 个指定调用](writer_words_plan.md)

六种语法沿用原 48 题的字面量、手标和判定问题。将每次直接追加替换为两层本地调用和别名写入。两个分区各有 48 个会命中、48 个不会命中和 48 个超出支持范围的保护位置。

[原选项](results/writer_words/linux-before.json)保留全部 288 个位置。[开启后](results/writer_words/linux-after.json)常规 192 个位置全部符合标注，96 个保护仍保留。合计送审从 288 降到 192。Linux 总耗时约 272 → 622 ms，[Windows](results/writer_words/windows-after.json)约 602 → 1201 ms，两端逐项报告摘要相同。每题单独从源码求解并生成队列，不含重复定位。新选项多做了写入展开和文字性质求解。只计预选位置，未向其他调用或真实项目外推。

运行 `python -m evaluation.quality.writer_words_study` 可核对两端前后记录。
