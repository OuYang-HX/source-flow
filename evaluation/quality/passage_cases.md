# 绘图实参来源题

每份 Drawing.cpp 独立。观察点为调用 mark 时的完整实参 ink。入口 render 的两个输入取 0 至 100，避免算术溢出。仅分析到达观察点的执行。所有代码都是教学文本，不执行。

每组 8 个普通结构各出两题，再加 6 个保护结构，共 22 题。两组共 44 题。下表列出每个普通结构在观察点的值。令 F 分别为入口 width 或整数字面量 7，对应 parameter-component 和 literal-only。

| calibration | ink | heldout | ink |
| --- | --- | --- | --- |
| snapshot | F | cross_copy | F |
| replace | F | two_offsets | F + 5 + 6 |
| offset | F + 2 | shared_input | (F + 8) + (F + 8) |
| temporary | F | probe_inside | F |
| stamp | F | frozen_value | F + 9 |
| double_bind | F + 3 | reverse_bind | F + 10 |
| local_copy | F + 4 | successive | F |
| forward | F | three_calls | F + 13 |

来源取上表表达式各项在源码中的唯一位置。width 取 render 形参声明名，数字取实际参与计算的整段数字。按值复制保留复制时的值，引用按同一存储的写入顺序更新。shared_input 两次读取共享同一组来源。临时算术值传给外部按值函数时，局部变量地址未暴露，探测计算中的数字不计。题面中的方括号标注这些位置，生成时去掉括号，按 UTF-8 字节序给出去重的半开区间。

保护题统一为 unknown，来源为空。未定义函数可能通过引用写入，也可能保存地址并在后续外部调用时写入，期间重新赋值无法排除后一种影响。分支和指针写入在本题支持范围之外，即使某个指针目标可以人工识别，也要求保留未知。题面及标注独立固定，禁止根据运行结果调整。
