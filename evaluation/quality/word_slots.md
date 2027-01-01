# 只有指定入口的输入能变时，结果会改变吗

在 [argument_language](open_words.md) 的 `question="changes"` 上指定 `entry`、`inputMask`，可选 `entryFile`。掩码由位置决定，第一位取 1，第二位取 2，允许前两位一起变取 3。最多八个形参。只在显式给出的快照中，从所选实参往回查到声明就停止，上游的常量调用不会把这个边界封闭。声明重名、缺失或另一个未知入口影响结果时留审。

```python
def paint(x, y):
    draw(x, x, y)
```

```json
{
  "model": "dfa", "selection": "sequence", "question": "changes",
  "entry": "paint", "inputMask": 1,
  "alphabet": "~", "initial": 0, "accepting": "01",
  "transitions": [[1, 0], [0, 1]]
}
```

上面的观察者统计 ~ 的数量是否为奇数。`usedMask=3` 表示两个参数均参与，`outcomes=["mixed"]` 表示总体上两种结果皆可达。给定任意 y，重复两次的 x 都不会改变奇偶，因而 `influence=[false]`。换成 `inputMask=2` 则能改变结果。

## 如何固定其他值

每个书写调用组合单独核算。[计算过程](../../jstring/word_influence.py)按未选输入的完整状态变换和可能影响[局部分支](guard_words.md)的真值分组。组内的每种可变输入都能配同一个未选原文。只有同一组里存在两次均能到达观察点、分别接受与拒绝的取值，才判定指定输入能改变结果。`fixedCases` 是逐调用方参与比较的固定输入等价类数量，未读被选参数时记 0。分支可达性本身的变化不计入，外部输入角色由使用者提供。此处的阴性只对指定性质成立，文本内容仍可能不同。

## [预登记](word_slots_plan.md)与[结果](results/word_slots/checks.json)

在 32 道题、十种过程语法的 320 个位置中，不限定入口位置时原有问题会保留所有候选。启用入口限制后，校准组和留出组各 60 个阳性留审、60 个阴性排除、40 个未知保护留审。没有已标常规位置误报、漏报或未解。原始规则命中 1,050 个调用，最终保留 930 个，含 730 个未标注位置。新增 454、807 各十格条件证据。

Linux 单轮定位约 122 ms，320 处分析约 352 ms，普通上下文约 12 ms，带队列的上下文约 43 ms。运行 `python -m evaluation.quality.word_slots_study` 可复核。另有[跨文件和增量回归](../../tests/test_word_influence.py)，包括两个输入必须一起变化才能影响结果的情形。
