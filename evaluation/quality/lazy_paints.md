# 画室的共用画笔

每张题卡是一份独立的 Java 课堂片段。普通题中的静态字段 `brush` 初值默认为 null。观察点选中创建画笔的完整赋值表达式，左侧如有 `Scene.` 也包括在内，末尾分号不计入。start 和 end 是 UTF-8 左闭右开字节位置。

- singleton 问一次空值检查和随后的创建是否缺少共同的类锁。静态同步方法或覆盖两步的 `synchronized (Scene.class)` 记 absent。仅锁住创建、只锁 this 或两步都未加锁记 present。volatile 不改变这个判断。
- double 问两次空值检查中是否同时满足三个条件。外层检查不在类锁内，内层检查与创建同在类锁内，字段没有 volatile。全部满足记 present。普通反例中，字段有 volatile，或两层检查都在类锁内。

depth 是覆盖赋值点的同步方法与同步块总数，包括 this 锁和重复进入的类锁。普通大括号不计数。personal-lock 和 whole-block 的深度同为 1，前者锁住当前画室实例，后者锁住 Scene 类。locked-method 的静态同步方法与内部类锁各计一次。

继承、未知锁、额外赋值、显式提前初始化、缺少大括号或不同条件均作为保护题，记 unknown，depth 和 volatile 留空。两种题型各有校准、留出两组，每组两张 present、两张 absent、两张 unknown，共 24 张。题卡只比较上述源码条件，不推断实际运行时的调度。
