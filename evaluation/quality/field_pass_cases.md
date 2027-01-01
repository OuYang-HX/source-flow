# 绘画课的报错条和分组卡片

两项任务都由 `sketch(x, y, z)` 生成三个整数的容器，交给 `report(item)` 读取。有些题先经过 `forward(sheet)` 原样转交。展示函数留空，所有片段仅供静态阅读，无真实编号或学号。

- error（CWE-209，indexed）约定画错时才调用 sketch。x 是禁止写进公开报错内容的个人练习编号，y、z 是可公开的颜料编号。报错条用 `showError(v)` 展示错误信息中的一个数。数组初始按 x、y、z 顺序排列，Go 使用切片。
- card（CWE-359，fields）约定 x 是保密的个人学号，y 是公开色号，z 是公开组次。卡片初始分别存入 badge、paint、rank。`publicCard(v)` 向无权访问学号的其他组展示一个数。即使展示的是两个数之和，也要计入参与求和的学号。

输入、输出掩码均为 1。展示值的唯一依赖位图按 x、y、z 各占 1、2、4 合并，常量记 0。含 x 为 present，确认不含为 absent。保护题中，report 读取前或 sketch 借出容器给 lend 时，第三项大于零才改写。校准题将第二项写入第一项，留出题反向写入。两条路径对 x 的依赖不同，统一标为 unknown，依赖为 None。

| 分组 | 任务 | present | absent | unknown |
| --- | --- | --- | --- | --- |
| calibration | error | first-number [1]，copied-number [1] | second-number [2]，cleared-number [0] | uncertain-clear，loan-before-report |
| calibration | card | badge-sample [1]，paint-total [3] | public-total [6]，rank-sample [4] | uncertain-badge，loan-before-copy |
| heldout | error | wrong-slot [1]，shifted-number [1] | fixed-slot [4]，last-number [2] | uncertain-shift，loan-before-relay |
| heldout | card | badge-in-paint [5]，forwarded-badge [3] | replaced-badge [6]，forwarded-rank [4] | uncertain-paint，loan-before-total |

wrong-slot 通过别名改写第二项，读取第一项时仍得到 x。fixed-slot 经别名将第一项改为 z。forwarded-badge 将 x 写到 rank，转交后抄下该值再加 paint，合并得到 [3]。replaced-badge 传入别名，原卡上的 badge 已改成 z，故展示值仅依赖 y 和 z。

Java、Python、JavaScript、TypeScript、TSX、ArkTS、Go 各 24 张，共 168 张。首行标明语言。`[start, end)` 只圈出 report 内的展示调用，按 UTF-8 字节计，含括号，排除分号和换行。
