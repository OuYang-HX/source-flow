# 判断实参的整数运算经历了什么

用 `--match --facts argument_policy --queue argument-policy` 选取完整调用。例中观察 `show(tint)`。

```c
unsigned int brighten(unsigned int shade) { return shade + 1U; }
void draw() {
    unsigned int tint = brighten(4294967295U);
    show(tint);
}
```

```json
{"model":"integer-event","abi":"c8-s16-i32","index":0,"event":"wrap-add"}
```

结果为 `present`。助手函数内的加法超过 32 位无符号数的上界。把形参改为 `unsigned short`，则会先在传参时变窄。小整数提升到 `int`，再随 `1U` 转成 `unsigned int`。这次加法落在范围内。选 `narrowing` 可以单独核对传入时的损失。

| event | 观察的事件 |
| --- | --- |
| wrap-add | 无符号加法越过上界 |
| wrap-sub | 无符号减法低于零 |
| negative-to-unsigned | 负整数转为无符号整数 |
| unsigned-to-signed | 无符号整数转为有符号整数且超出目标范围 |
| narrowing | 转到更窄的整数类型且原值超出范围 |
| shift-count | 移位距离为负，或不小于提升后的左操作数位数 |

`steps` 按依赖顺序给出位置、操作、类型、来源编号和区间关系。对移位，区间指距离的有效范围。其余步骤比较数学结果与目标类型。`occurrences` 只列出选中事件的步骤编号。一个转换可以满足两个不同问题。对同一个位置批量提问会共享计算，不共享可变答案。旧值被覆盖后不再计入新值的依赖。`absent` 仅表示所选事件没有出现在该值的运算依赖内。

## 适用范围

限定 C、C++ 共同的普通整数运算。由调用方指定二进制补码无填充位模型，显式有符号及无符号字符 8 位、短整数 16 位、整数 32 位。十进制字面量可带 U，支持局部初始化、赋值、按值调用、显式转换、正负号、加减乘及移位。按提升规则处理左右操作数，不把窄整数之间的减法误算成无符号回绕。参考 [C 草案 N1570 第 6.3.1、6.5.7 节](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)、C++ [算术转换](https://eel.is/c++draft/expr.arith.conv)、[整数转换](https://eel.is/c++draft/conv.integral)和[移位](https://eel.is/c++draft/expr.shift)。

不读取编译选项。假定有效、无宏、无隐藏效果的源码，仅处理同文件直线过程与直接助手，观察调用省略的形参转换不计。在选中表达式最外层可以只判明非法移位距离或到有符号类型的超界转换输入，此时 `terminalOnly` 为真。需要这些操作的后续结果、有符号算术超界、位宽未定或无法识别的行为均保留。预算上限为文件 8192 个节点、6 层助手、64 次调用、2048 次表达式访问和 256 条证据。条件成立时仍需要结合意图检视。

## [固定教学对照](int_event_plan.md)

两个系统的 120 个选点中，96 个常规判断及证据与登记一致，24 个保护项留队。校准和留出各 24 正、24 负和 12 个保护项。合计队列误报 48 → 0、漏报 0 → 0。46 个无标签内层调用全部留队，候选 166 → 118。选点非空上下文 79202 → 55266 字节。Linux 和 Windows 单次求解约 52 和 169 毫秒，生成筛后上下文约 8 和 62 毫秒，不含定位。复用旧定位重算前两批的 476 个浮点答案，两端均无差异。

运行 `python -m evaluation.quality.int_event_study --capture NEW` 重新采集。六个条件与 CWE-128、191、195、196、197、1335 的运算部分相关。没有判断意图、外部可控性或真实影响，不能据此宣布相应弱点已经完整覆盖。
