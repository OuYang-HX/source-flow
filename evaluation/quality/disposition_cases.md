# 绘图句柄的五组人工标注

这些绘图文本只供静态读取，不执行。标记的空函数体或原样返回值仅用于呈现各语言的声明。每次调用 `issue(n)` 或 `mix(n)` 都产生独立身份，即使数字相同。赋值、按值传参、返回值均可复制身份。覆盖变量不会注销旧身份。辅助函数无递归，按语句顺序理解。

每题选中 `paint` 的最后一句调用。下表条件成立标为 `present`，否则为 `absent`。

| 模型 | 选中调用 | 判定条件 |
| --- | --- | --- |
| double-release | retire(x) | 此前已注销过 x 所指身份，含通过副本或辅助函数注销 |
| wrong-family | retire(x) 或 drain(x) | 用 retire 注销 mix 产生的身份，或用 drain 注销 issue 产生的身份 |
| uncleared-release | retire(x) | 此身份初始干净，color 写入、wipe 清除，注销前仍有未清除的写入 |
| outstanding-end | color(x) | 全图尚有未注销身份，含已丢失全部副本的身份。末句只标记结束，x 可已注销 |
| peak-cost | color(x) | 自开头至此的活跃成本总和曾严格超过 10。issue(n) 增加 n，注销扣除 n，复制与丢失均不改变成本 |

例如 heavy-front 先占用 8 和 2，fold 注销 2 后再增加 4，峰值为 12。light-front 注销 8，历史峰值为 10。两题观察前都注销了返回的身份。

每个模型分 calibration 与 heldout，各有两道成立、两道不成立及两道保护题。保护题包含未定义的 glaze 调用或复合实参，超出约定范围，统一标为 `unknown`。十种语法共用这 60 张题卡，生成 600 份文本。题卡的 family 区分场景，group 为 regular 或 protection。

`cases()` 返回的 start、end 和 argStart、argEnd 分别给出完整调用和单个实参在 UTF-8 源文本中的左闭右开字节范围。options 给出本题模型、标记名和适用的阈值。测试只核对题卡、人工清单和标注位置。
