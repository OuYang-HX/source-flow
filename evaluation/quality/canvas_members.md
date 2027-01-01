# 画布上的 C++ 记号

画室在 Scene 中用一个整数记录画布记号。每张题卡选中一条完整字段声明。只读题面，不执行任何方法。

| 题组 | 判定问题 |
| --- | --- |
| open | 该字段是否属于 public 区段？ |
| variable | 该字段是否属于 public 区段且没有 const？ |
| publicUse | 是否有同类 public 方法直接读写选中的 private 字段，或通过同类 private 方法读写它？ |

class 默认 private，struct 默认 public。遇到访问标签后，后续成员采用最近一个标签的权限，直到下一个标签或类结束。reopened-paper 中的 protected 随后被 public 覆盖，因此该字段满足 open。fixed-arc 的字段也公开，但有 const，不满足 variable。题卡的 final 属性记录字段有无 const，nested 为 top。

publicUse 的 hops 是从公开入口到实际读写字段为止的最短方法数，包括入口和读写方法。直接读写记 1，经过一个或两个私有方法分别记 2、3。没有这类路径记 0。write-ink 中的 this->ink 明确指向字段，shadow-ink 返回同名形参。detached-read 虽有私有方法读取字段，但公开入口没有调用它。

符合题意记 present，不符合记 absent。基类、宏、mutable、volatile、重载、递归和外部调用作为保护题，记 unknown，字段属性及适用的 hops 均留为 None。

每个题组有六张校准题和六张留出题，共 36 张。`[start, end)` 按 UTF-8 字节选中字段声明，包含限定词、初始化式和末尾分号，排除访问标签、缩进与换行。
