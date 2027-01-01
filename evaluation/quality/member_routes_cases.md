# 绘画课的字段与方法

每张题卡给出一份独立的 `Scene.java`，指定一个需要保护的整数记录。选区从目标字段声明的第一个词开始，包含末尾分号。`start` 和 `end` 按 UTF-8 字节计，左闭右开。其余字段只作对照。所有题卡仅供静态阅读。

| 课例 | 题面规定的 present 条件 |
| --- | --- |
| copy | 类直接声明实现 `java.lang.Cloneable`，且选中字段属于实例。 |
| persist | 类直接声明实现 `java.io.Serializable`，且选中字段属于实例并且没有 `transient` 修饰。 |
| publicUse | 从本类某个 public 实例方法出发，直接或经本类 private 方法读写选中的 private 实例字段。 |

普通题未满足对应条件时记 absent。前两组只考察声明，不能由此推断实际发生过复制或保存。`final` 单独记录。没有访问修饰词的字段记为 package，普通题中的类均位于顶层。

publicUse 的 `hops` 是最短路径上的方法数，包括起点。direct-write 中赋值左侧的 `this.shade` 指向字段，右侧是同名参数，记 1。layered-write 从 draw 经过 layer 到 stamp，记 3。layered-shadow 的 stamp 只改写同名参数，记 0。separate-edge 虽有私有方法读取 shade，公开方法只通向 edge，亦记 0。

每组含校准和留出两份，每份各两张 present、absent 和 unknown，共 36 张。带继承、不明接口、泛型、标记类显式方法，以及方法路径中的递归或外部调用均为保护题。保护题记 unknown，访问修饰、final、嵌套位置和适用的路径长度留空。
