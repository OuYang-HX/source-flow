# 同一契约下的多位置复核

`Inspector.decide_many` 与 `value-schema` 队列各自最多保留上一次成功解析的结构契约。批次结束即释放。每个输入依然经过类型和预算检查。原始结构按校验过的契约摘要复用，复查时按重新验证过的匿名结构字节复用，不依赖外部提供的标签。字段编号、数值排序、正则匹配位、动态作用域栈、求值预算和证据都逐次独立。

[固定测试](document_batch_plan.md)每批 36 个位置，预热一次，五轮中位数。两端改动前后完整响应和队列哈希全部相同。下表单位为 ms。

| 工作负载 | [Linux 前](results/document_batch/linux-before.json) → [后](results/document_batch/linux-after.json) | [Windows 前](results/document_batch/windows-before.json) → [后](results/document_batch/windows-after.json) |
| --- | ---: | ---: |
| JS 共享文档 | 17.03 → 11.46 | 33.47 → 27.91 |
| Python 共享文档 | 17.16 → 11.48 | 41.46 → 28.48 |
| JS 简单契约 | 7.58 → 7.21 | 15.86 → 17.96 |
| Python 简单契约 | 7.74 → 7.39 | 20.09 → 20.74 |
| JS 独立契约 | 13.22 → 13.72 | 30.99 → 33.36 |
| Python 独立契约 | 13.28 → 13.88 | 31.36 → 33.04 |

同一复杂契约命中多个位置有明显收益。简单契约的 Windows 中位数有所增加，独立契约在两端均有约 4% 至 8% 的额外开销。独立组只计决策，与包含队列的共享组分别比较各自前后。此处不含定位和网络传输。
