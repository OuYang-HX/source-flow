# 绘画课的可见动作

课堂约定 `sketch(x, y, z)` 三个整数各取 0 或 1。观察者可以知道 y、z，无权知道内部选择 x。每次固定 y、z，只改变 x。所有片段只供静态阅读。

- motion（CWE-205）让观察者看到 `showMotion(a[0])` 的动作编号，输出掩码为 1。
- steps（CWE-206）让观察者分别看到 `showSteps(a[0], a[1])` 的两个步骤数，输出掩码为 3。常规题保持两步总和不随 x 改变。例如 reverse 的 (1, 2) 和 (2, 1) 总和都是 3，但观察者可以区分先后两步。

两题均取输入掩码 1。每张常规题的 `table` 有八行，按 000、001、010、011、100、101、110、111 的 xyz 顺序记录展示参数列表。题库手写数字串中每个空格分隔一行，每个数字代表一个参数。前四行与后四行逐对比较，有一对不同即为 changes，全部相同为 stable。

`dependencies` 逐个展示位置合并 x、y、z 的位值 1、2、4。结构依赖计入选择不同赋值的条件，即使两臂算得相同。只有真臂写入时也计入原值。same-height 的 y + 1 与 1 + y 对任意输入相等，因此结构掩码为 3，观察结果仍为 stable。

| 分组 | 任务 | changes | stable，结构含 x | stable，结构无 x |
| --- | --- | --- | --- | --- |
| calibration | motion | lift [1]，side-brush [7] | same-height [3] | open-palette [6] |
| heldout | motion | high-arc [5]，select-arc [7] | double-arc [5] | open-arc [6] |
| calibration | steps | reverse [1,1]，split-turn [3,3] | same-beat [5,5] | open-turn [4,4] |
| heldout | steps | paired-strokes [7,7]，long-stroke [5,5] | double-stroke [3,3] | open-stroke [6,6] |

每组另有两张保护题。moving 系列的动态下标限定在 0 和 1，borrowed 系列将数组交给未给出定义的 lend。两类均标 unknown，真值表和依赖均为 None。

Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go 各 24 张，共 168 张。`[start, end)` 按 UTF-8 字节标记整个展示调用，包含括号，排除分号和换行。
