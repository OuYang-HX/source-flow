# 哪次调用把异常传到了调用方的出口

在 `--match --facts call_contexts --queue call-contexts` 下使用以下合同。

```json
{"model":"exception-escape","branches":"zero-tests"}
```

```python
def blend(p):
    raise ValueError()

def paint(p):
    try:
        blend(p)
    except ValueError:
        blend(p)
```

两次调用共享相同的函数、参数和抛出位置。选第一处时，两个输入的 `propagated` 和 `exceptional` 均为 `[0,1]`，`matching` 为空。异常确实传给了 `paint`，但已被捕获。第二次调用产生的是另一次抛出。选第二处时，`matching` 为 `[0,1]`。若改为在处理器里原样 `raise`，第一处的异常就会到达出口。

- 输入组合按声明顺序从左到右判零，最后一个形参变化最快。`reached` 为到达选点的输入行，`propagated` 为选中调用传出异常的行，`exceptional` 为包含它的过程最终异常退出的行。`matching` 还要求同一次抛出。完全未到达、无法解析和超限均保留。
- 对每个同文件过程和实参组合只保存一次摘要。抛出来源由局部事件序号和沿途调用序号组成。原样重抛保留来源，新的抛出创建新来源。队列按子调用在前的顺序复查实参换位、常量、条件、控制转移和来源。共用摘要的返回结果彼此隔离。模型页只需取得命中行和对应的调用、抛出行号。
- 使用[显式异常的语义子集](brush_unwind.md)。限 4 个形参、6 层直接调用、32 个过程、128 份摘要、1536 个记录动作和 8192 步。支持直接传形参、小整数、显式抛出与重抛、捕获、清理、提前返回。按无返回值过程和已知类型层级解释。没有推断隐式异常、跨文件派发或更外层调用者的处理行为。

## [冻结对照](escape_plan.md)

Linux 和 Windows 在 312 个选点上的评分相同。校准及留出各有 65 个命中、65 个排除和 26 个保护项。260 个常规项的四个集合都与独立解释相符，52 个保护项留队。在这一组中队列误报从 130 个降到 0 个，漏报维持 0 个。宽规则加上 448 个未标注调用为 760 → 630。选点非空上下文 212682 → 143471 字节。

Linux 复用原定位，复核与入队约 350、36 ms。Windows 独立定位约 4143 ms，复核与入队约 729、78 ms。按 [CWE-248 条件](results/escape/layer.json)增加 5 个语法格，Java 和 Python 原来已有其他条件证据。

## 同一过程内 12 个不同选点

`python -m evaluation.quality.exit_batch` 比较同一 `Inspector` 上逐条 `decide` 与一次 `decide_many`，每轮均从新快照开始。预热后交替运行 5 轮，完整回答摘要跨方式、跨系统一致。下表是毫秒中位数，包含解析与求解，排除 ast-grep 定位和队列生成。

| 语法 | [Linux 逐条](results/exit_batch/linux.json) | Linux 合并 | [Windows 逐条](results/exit_batch/windows.json) | Windows 合并 |
| --- | ---: | ---: | ---: | ---: |
| Python | 21.48 | 6.55 | 47.90 | 16.47 |
| JavaScript | 14.47 | 6.70 | 32.52 | 15.55 |
| Java | 15.88 | 6.60 | 37.65 | 15.57 |
| C++ | 14.14 | 5.95 | 34.27 | 14.81 |

收益来自同一过程的重复询问，不能直接推算整仓吞吐。
