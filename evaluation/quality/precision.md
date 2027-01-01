# 查看调用参数是否超过浮点误差容限

用 `--match --facts argument_policy --queue argument-policy` 选中整个调用。例如下面的 `show(point)`。

```python
def blend(a, b):
    return a + b
def draw():
    x = 0.1
    y = 0.2
    point = blend(x, y) - 0.3
    show(point)
```

```json
{"model":"binary-error","format":"binary64","index":0,"tolerance":"1e-12"}
```

数学值为零。逐步按 binary64 存储会得到一个很小的正数。`direction` 取 1，`margin` 取 −1，误差在上述容差内，返回 `absent`。容差改为 `"0"` 时返回 `present`。恰好等于上限仍在容差内。某个字面量不能被精确表示，经过后续运算也可能恰好恢复正确结果。

## 如何判读

- 与[单字面量的可表示性](representation.md)分开。对选中参数的相关步骤维护两条值，一条用精确有理数，另一条每次以已存储值计算，再按统一格式就近舍入，中点取偶数。用整数商和余数处理子正规数、进位和中点。两个零按数学值相等。
- `steps` 保留依赖的步骤编号、源码位置、运算、本次舍入方向及累计误差方向。−1、0、1 表示偏小、相等、偏大。`margin` 比较最终绝对误差与非负十进制容差。原始数字和容差不会写入模型摘要。队列校验证据结构、符号和容差关系，不能仅凭摘要重新计算完整数值。
- 输入限可验证的直线代码、十进制实数字面量、局部声明与重新赋值、同文件中单一可解析的直接返回助手，以及正负号和四则运算。观察过程无形参。Python 和 ECMAScript 系列限 binary64。Java、C、C++、Rust、Go 显式选择统一的 binary32 或 binary64。Go 的二元式仅接受已绑定浮点变量。假定没有额外精度、隐式转换、融合或重新结合。C 和 C++ 的格式与舍入规则由调用方声明，工具不猜 ABI。
- 限 6 层助手、64 次调用、2048 次表达式访问、256 个数值步骤，分子分母各最多 8192 位。控制流、混合格式、非有限结果、除零、未知调用和超限留队。结果只表示给定模型下的误差条件。容差是否适用仍由检视者判断。

参考 [Python 浮点说明](https://docs.python.org/3.12/tutorial/floatingpoint.html)、[JLS 浮点表达式](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html#jls-15.4)、[ECMAScript Number](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-ecmascript-language-types-number-type)、[Go 规范](https://go.dev/ref/spec#Constants)、[Rust 浮点](https://doc.rust-lang.org/std/primitive.f32.html)。

## [预登记](precision_plan.md)及结果

两端的 330 个常规判断和全部步骤与独立参考一致。校准、留出各 90 个保留、75 个排除和 45 个保护项。90 个保护项全留队。队列误报 150 → 0，漏报仍为 0。选点 420 → 270，包含 285 个未标注调用后为 705 → 555。选点非空上下文 289881 → 213796 字节。Linux 复用位置后复核和入队约 236、26 ms。Windows 独立定位约 4360 ms，复核和入队约 592、104 ms。

[CWE-1339 条件证据](results/precision/layer.json)增加 Python、C、C++ 三个格子。其余已有其他条件事实。题目在不同语法或不同容差下重复，不作独立统计样本。

## 独立的公开转换对照

[CPython 原始数据](https://github.com/python/cpython/blob/v3.12.8/Lib/test/floating_points.txt)原本供[浮点表示往返测试](https://github.com/python/cpython/blob/v3.12.8/Lib/test/test_float.py#L694-L701)使用。本次按数值比较源十进制到 binary64 的转换，并用 Python 语法的调用核对误差方向及零容差判断。没有执行输入代码，也没有沿用原测试的往返判据。

保留 1016 条记录及其中重复的拼写。19 条可精确表示。两端的数值和判断分别均为 1016/1016，完整输出摘要相同。[Linux 约 204 ms](results/public_decimals/linux.json)，[Windows 约 464 ms](results/public_decimals/windows.json)，包括逐条创建快照、求解和摘要，不含下载。它们不计入前面的计分。
