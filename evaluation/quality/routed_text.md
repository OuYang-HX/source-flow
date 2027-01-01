# 同时判断去向和原文来源

`argument_transfer` 在一个完整调用上检查指定列是否携带某个入口的原文片段。沿用 ast-grep 提供的字节范围。下例中标记的 `x` 只被送往 `box`。

```python
def place(k, v):
    draw(k, v)

def paint(x, y):
    place("paper", y)
    place("box", x)
```

在 `draw(k, v)` 的完整范围上使用以下契约。

```json
{
  "entry": "paint", "inputMask": 1, "outputMask": 2,
  "where": [{"argument": 0, "op": "eq", "value": "paper"}]
}
```

- `inputMask` 和 `outputMask` 分别选入口形参和调用实参。第 1 列的位为 1，第 2 列为 2，可以合并多个位。`where` 按从零开始的实参序号检查 `eq`、`starts`、`ends`、`contains`，所有条件必须同时成立。字符串区分大小写。
- 这里 `origins` 是 `[[0,2],[0,1]]`。每行对应一组绑定，每列用位集合表示来自哪些形参。`admitted` 为 `[true,false]`，`transferred` 为 `[false,false]`。若第二次调用也使用 `paper`，就会保留这一项。即便 `x` 被限制成一种拼写，复制 `x` 仍属于传递。只问改变输入是否改变文字时用[原文变化](exact_words.md)。
- `source-flow review` 使用 `--match --facts argument_transfer --contract … --format context --queue argument-transfer`。只有完整的阴性通过来源图和条件表重放才从这个队列移出。正例、未知、超限和报告结构不一致的项均保留。两版比较沿用同一契约，入口声明在另一文件时指定 `entryFile` 并提供该文件。

## 范围和代价

使用[已有跨过程文本来源图](open_words.md)，共享一次调用中的各列选择。经由复制、拼接和原样返回的片段保留来源。每个调用组合分别计算来源位和条件可满足性。条件复用同一输入的状态变换，不能为同一字符串的两次读取任取不同值。支持显式的 `letters` 输入字母表、[局部路径条件](guard_words.md)和[本地容器](stored_words.md)，后两者限各自支持的语法。C、C++、Rust 允许同一过程先声明只读文本局部量，再连续调用已核定签名的同文件函数。没有通用内存或指针模型。

一个问题最多检查八个文本实参、八个条件、64 个调用组合和 4,096 个条件组合。需要所有参与的实参可解释，不能确认的转换、名称、写入和输入会保留。默认查看书写的调用组合，不保证上游调用一定执行。`conditions="local"` 可加入观测点本地的分支条件。调用者提供目标列、原文含义及接收约定。该问题不能判断隐式控制流、真实信任关系或实际存储行为。

## [固定的 72 道题](routed_text_plan.md)

各题渲染成十种过程语法，所有 720 个位置均由原规则定位。480 个常规位置一半阳性，一半阴性，另有 240 个保护位置。表内未知只统计常规位置。

| 方法 | 常规未知 | 误留 | 漏留 | 保护移出 |
| --- | ---: | ---: | ---: | ---: |
| [原有无条件依赖队列](results/routed_text/baseline.json) | 288 | 240 | 0 | 0 |
| [按调用关联各列](results/routed_text/initial/checks.json) | 144 | 72 | 0 | 0 |
| [支持连续只读调用](results/routed_text/checks.json) | 0 | 0 | 0 | 0 |

校准和留出各核对 240 个常规位置的所有行与 120 个保护。完整 4,130 个定位中，3,410 个无标签位置都保留，送审量减少 240 个，约 5.8%。六种角色增加 60 个条件事实格，这些是受控题目的来源判断，不能当作六类实际风险的检出率。

Linux 单轮定位 191 毫秒，720 处检视 1.35 秒，输出队列上下文 110 毫秒。旧队列的 741 毫秒只包含检视和筛选，计时范围不同。复核命令如下。

```sh
python -m evaluation.quality.routed_baseline
python -m evaluation.quality.routed_text_study
python -m evaluation.quality.recheck_site routed_text_study
```
