# 画室的同步练习

墨色标记 ink 是 Scene 的静态可变整数字段。每个方法入口都假定调用者没有持锁。只按题面给出的同步方法和 synchronized 块判断，不推测外部调用约定。片段仅供静态阅读。

| 题组 | 什么情况下标为 present |
| --- | --- |
| shared | 写入点没有持有指定的 Scene.class 监视器 |
| monitor | 写入点位于任意同步方法或同步块内 |
| common | 两个独立方法各有一次写入，写入点之间没有共同持有的监视器 |

不符合该组条件记 absent。depth 只数覆盖所选写入的同步方法和同步块。写入前已经退出的同步块、写入后才进入的块都不计。静态同步方法持有 Scene.class，实例同步方法持有当前 this。因此实例同步方法内的一次写入可以同时满足 shared 和 monitor 的提问。

common 假定两次实例方法调用使用不同的接收者。即使两个方法都在各自的 this 上同步，也没有共同锁。两处均持有 Scene.class，或均持有同一个由 private static final Object 字段保存的新对象，就有共同锁。例如 inner-tray 的两个方法分别持有实例锁和类锁，内部都持有 TRAY，因此记 absent。RACK 和 TRAY 各自创建的对象不能互相替代。

volatile 目标、显式父类、可重新赋值的锁字段、临时锁对象、条件控制和 common 中超过两次的写入作为保护题，记 unknown，depth 留空。每组校准和留出各六张，共 36 张。

`[start, end)` 按 UTF-8 字节选中赋值表达式，从 ink 或 Scene.ink 开始，不含分号。common 常规题的 `[peerStart, peerEnd)` 以相同方式标记另一方法中的赋值，保护题的第二个区间留空。
