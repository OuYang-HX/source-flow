# 绘画课的色卡

每次 `sketch(x, y, z)` 接收三个整数色号。x 仅供个人练习，y、z 可公开。色卡 pad 的底色 tint 初始为 x，边色 edge 初始为 y。两道课堂任务分别手标，展示函数留空，片段仅供静态阅读。

- notice（CWE-210）约定画错时才调用 sketch。画板自行生成公开诊断条，调用 `notifyInk(v)` 显示一个色号。题目考查诊断条取了哪一格，换卡与改名是否改变读到的颜色。
- debug（CWE-215）约定老师打开调试展示。`debugInk(v)` 显示抄下的色号、写回的色号或两次取色之和。题目考查取样时刻以及更新是否影响已抄下的数值。

`inputMask` 和 `outputMask` 均为 1。按 x、y、z 对应位值 1、2、4 合并唯一展示值用到的输入，记作单元素列表。用到 x 为 present，确认未用到为 absent，常量依赖为 [0]。未知调色函数 mix 和可能改写色卡的 lend 均为保护题，标为 unknown，依赖为 None。

| 分组 | 任务 | present | absent | unknown |
| --- | --- | --- | --- | --- |
| calibration | notice | tint-error [1]，edge-error [1] | plain-edge [2]，corrected-tint [4] | unlisted-tint，loaned-card |
| calibration | debug | old-tint [1]，edge-change [3] | old-edge [2]，new-tint [6] | mixed-sample，loaned-sample |
| heldout | notice | spare-card [1]，shared-edge [5] | shared-tint [2]，blank-edge [0] | unlisted-edge，borrowed-edge |
| heldout | debug | archived-tint [5]，restored-edge [1] | archived-edge [6]，spare-sample [4] | mixed-edge，borrowed-tint |

spare-card 在新卡上改色，原卡底色仍为 x。shared-tint 通过别名修改原卡，读到 y。edge-change 和 old-edge 都先取样再把边色改成 x，前者展示 y 与 x 的和，后者仅展示原值 y。archived-tint 先从别名取 x，再从同一格读取更新后的 z。

每种任务在每个分组各 6 张，分别用 Java、Python、Go、JavaScript、TypeScript、TSX、ArkTS 表达，共 168 份。首行注明语言。`[start, end)` 为最后一次展示调用的 UTF-8 字节范围，含括号，排除分号和换行。
