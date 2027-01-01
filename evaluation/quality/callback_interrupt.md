# 一个回调能否插在另一回调的两步之间

两边都写同一资源，未必存在打断读取和提交的机会。下例在读、写时都屏蔽频道 9，中间有一次恢复，所以对方仍能插入。

```python
def paint(v):
    cover(9)
    look(2)
    uncover(9)
    cover(9)
    mark(2)

def shade(v):
    mark(2)

def sketch():
    listen(7, paint)
    listen(9, shade)
```

定位整次 `listen(7, paint)`。已有 ast-grep 命中可用 `--match --facts call_contexts --queue call-contexts` 搭配以下契约。

```json
{"model":"callback-interrupt","query":"update","register":"listen","branches":"zero-tests","read":"look","write":"mark","enter":"cover","leave":"uncover"}
```

`witnesses` 每行给出的位置是左侧读取 1 和右侧写入 0。`windows` 的 `[2,4]` 指左侧事件 2 之后可以插入，事件 4 提交。事件从 0 编号。中途同键重读替换快照，另一方只读不算冲突。选择右侧注册则交换打断方向。

若要检查不能同时使用的操作，将 `query` 改为 `active`，并将 `read`、`write` 分别换为 `open`、`close`，绑定到实际的开始与结束角色。两个回调按键独立配对。任意输入引起重复开启、无开启的关闭或退出未闭合都使整项未知。

同一文件内恰好两次无条件注册。每一方接收一个独立、稳定、只按零值分支的数值。每个动作后检查对方频道的屏蔽状态。键和频道只比较相等，参数可以同时充当键与屏蔽目标。允许助手调用和提前返回。只考虑一次完整插入，不推断实际注册、运行时调度、系统信号或平台 API 的性质。超预算、未知动作或不可复核的负例都进入检视队列。

## [手写标签与独立枚举](callback_interrupt_plan.md) · [固定结果](results/callback_interrupt/)

更新与活动两种模式共 40 个结构，10 种语法共 400 个实例。每种模式每区 40 个正例、40 个负例均与独立判定一致，20 个保护例保持未知。Linux、Windows 一致，复核两个既有回调集 800 个答案未变。

全部 4,760 个调用位置中有 400 个注册位置带标签。队列保留 160 个满足、80 个未知、4,360 个无标签位置，共 4,600 个。仅 C 和 C++ 的条件事实归入 CWE-364 和 CWE-828。其余语法用来检查通用回调语义。SQL 不在本模型范围内。
