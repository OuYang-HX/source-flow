# 调用实参上的序列边界

已有规则匹配 `emit($STRIP, $N)` 时，选中 `STRIP` 的完整标识符。`sequence_boundary` 从当前调用前的数组快照计算窗口内第一个标记的位置。不执行目标代码，也不要求编译。可直接运行仓库中的[绘图示例](../../examples/sequence_review.py)。

```sh
uv run --no-sync python -m examples.sequence_review
```

输出中的 `declared` 是调用方提供的元素个数，`first` 是相对于窗口起点的偏移。辅助函数把下标 2 改写为 0，调用结束后的恢复赋值对这次观察没有影响。

```text
before aligned declared 2 first 2
after early declared 2 first 1
```

## 复用现有 PR 计划

在 [review --plan](mixed_review.md) 的 JSON 中加入这个规则。将 `strip` 换成已有规则的 ID，捕获名按实际记录填写。

```json
{
  "strip": {
    "fact": "sequence_boundary",
    "capture": "STRIP",
    "contract": {
      "selection": "argument", "model": "counted", "countArgument": 1,
      "start": 1, "marker": 0, "helpers": "locals"
    },
    "queue": "sequence-boundary"
  }
}
```

下标从 0 起算。`countArgument` 指调用的另一个实参，可取小整数常量或已知数组的常量下标读取。若长度在数组内部，改用 `countIndex`。二者只能选一个。`model="terminated"` 只检查标记存在性，无计数配置。`extent` 缺省时使用从 `start` 到数组末尾的窗口。原有的末尾读取和 SQL 投影无需传 `selection`。

适用范围沿用[数组写入](sequence_helpers.md)的十种过程式语法。在普通函数的直接调用语句中观察整个数组变量。事前的同文件写入需启用 `helpers="locals"`。兄弟实参必须为可确认的无副作用表达式。嵌套调用、未解析的前置调用、动态下标、越界、缺失计数和不支持的语法均保留为未知。此模式不适用于 SQL。

报告附带调用范围、选中位置、实参总数，使用独立长度时还给出计数位置。精简上下文只列序号和计数等元数据。队列仅排除经核验的对齐结果。结论依赖显式窗口、标记、计数语义和普通执行假设，不能推断接收函数的真实行为。该扩展只统计功能回归，不另计 CWE 或独立样本。
