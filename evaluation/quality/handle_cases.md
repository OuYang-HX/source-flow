# 按值传递的绘图句柄

`handle_cases.cases()` 返回 240 条独立题目。源码只供静态阅读，不编译、不执行。每题使用独立的虚拟文件，以 `id` 区分。开头的中文注释使字符位置与 UTF-8 字节位置不同。`[start, end)` 选中 `paint` 最后一条语句的完整 `color(局部名)`，不含分号。此前的着色调用不作为判题位置。

题面在源码之外规定三个角色。每次 `issue(n)` 都发放一个全新句柄，n 只是调色板编号。复制、按值传参与投影返回保留句柄身份。`color(h)` 使用句柄，`retire(h)` 关闭该身份，所有别名同时可见。源码中的三个占位函数只提供签名和最小函数体。

- `released-use` 问选中调用的实参是否已关闭。new-stroke 在中途用过已关闭的 z，末尾 z 已改指第二个句柄，因此答 absent。
- `lost-reference` 问选中调用之前是否曾因覆盖变量而丢失某个未关闭句柄的最后一个引用。退出作用域不算。finish-later 先用 b 覆盖 a，再关闭新 a，丢失的是第一个句柄，因此答 present。

Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、C、C++、Rust 各有下表全部题族。同族始终在同一分区。每个问题每个分区各有 40 道普通题和 20 道保护题，合计 160 道普通题、80 道保护题。

| 问题 | 分区 | present | absent | unknown |
| --- | --- | --- | --- | --- |
| released-use | calibration | copy-before、second-brush | copy-after、first-brush | missing-dryer、shifted-ink |
| released-use | heldout | rear-layer、late-stroke | front-layer、new-stroke | hidden-dryer、offset-layer |
| lost-reference | calibration | plain-overwrite、finish-later | saved-copy、finish-earlier | missing-cache、adjusted-copy |
| lost-reference | heldout | last-copy、background-copy | shared-copy、foreground-copy | hidden-cache、shifted-frame |

普通题只用顺序语句、局部变量和同文件直接调用。保护题含未定义调用或计算所得的实参，超出题设范围。配方手写答案，测试单独按发放顺序编号，记录末尾局部绑定和已关闭集合。普通题没有外部存储，丢失的身份无法再次取得，所以末尾仍未关闭且没有局部引用的身份足以核对覆盖丢失。
