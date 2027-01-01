# 顺着直接调用追踪容器追加

[调用方溯源示例](../../docs/caller-components.zh.md#让辅助函数写入同一对象)使用 `argument_sources`。新增可选项 `"writes":"local"` 依赖 `"returns":"text"`、`"storage":"accumulators"` 和完整实参。原选项行为不变。

从物化读取向前查找局部对象，每次赋值只改变对应的绑定。辅助函数内允许局部别名、文字与拼接、向显式参数追加及直接转调。按形参角色形成有序写入列表，再代入实际身份。两个目标可能是同一个容器。参数顺序变化、之后重新绑定或先前已取得的文字都要分别处理。完整记录的 `storageEvents` 包含调用位置、目标声明和实际操作位置。上下文只输出计数。

每个辅助函数最多 8 个形参、32 个语句和 32 个追加动作，最多 6 层直接调用。仍受原有节点、位置和工作量上限约束。只分析直线执行、普通文本和标准容器。涉及转义、不可见副作用、可变控制流、递归、未知签名或超限时保留复核。`parameter-component` 只表示存在开放形参来源，是否来自外部仍需看更大范围。

## [同一次定位的对照](caption_write_plan.md)

每组 12 张原题分别渲染成 Java、Python、JavaScript、TypeScript、TSX 和 ArkTS。两区合计 144 个指定实参。两端原始结果和计分摘要逐字节相同，[独立旧版本摘要](../../tests/test_caption_write_study.py)也与关闭选项时相符。

| 每个分区 | 开启前 | 开启后 |
| --- | ---: | ---: |
| 常规位置有正确来源和一致性 | 0 | 60 |
| 只含固定文字，仍送审 | 30 | 0 |
| 含开放参数，已送审 | 30 | 30 |
| 未知保护，已送审 | 12 | 12 |

指定位置送审从 144 降到 84，非空队列页字节合计从 155424 降到 102736。另有 327 个未标注的语法匹配，全部计入送审，总数从 471 降到 411。两个分区均无漏留或答案退步。

[Linux](results/caption_write/checks.json)定位约 89 ms，两种选项求解分别约 119、311 ms。Windows 定位约 2264 ms，两种选项求解约 240、606 ms。每个位置独立建一次检视，未复用上个位置的快照。额外耗时来自继续解析实际写入和调用方。两种选项交替先跑，单轮仅作量级参考。后续多位置性能单独报告。

```sh
python -m evaluation.quality.caption_write_study
python -m evaluation.quality.caption_write_study --capture dist/new-caption-writes
```
