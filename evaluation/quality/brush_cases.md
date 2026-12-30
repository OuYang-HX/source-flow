# 画笔课堂评测协议

从 public 目录导入 evaluation.quality.brush_cases。frozen() 每次按固定顺序生成独立列表。常规题 160 道，分八个等量家族。保护题 4 道，涉及可变状态或写入，要求保留未决。

每项包含 id、language、file、source、start、end、family、group、truth。language 固定为 java。对 source 编码为 UTF-8 后取 [start,end)，范围自目标 assert 首字节到分号之后，不含缩进或换行。group 为 regular 或 protection，后者 truth 为 null。

常规题由结构计划先计算真值，再独立渲染源码。模型按层和笔画槽位枚举，每个循环至多五次，嵌套时按层累积。truth 中 enabled 和 disabled 分别表示全类启用和禁用断言。每种模式按输入掩码从零递增，声明顺序第一个参数对应最低位，1 表示真。零参数保留一行。

每行依次为 outcome、visits、failed。首次到达目标时通过、失败、禁用分别记 passed、stopped、skipped。未到达时按其他断言失败、提前返回、自然结束分别记 earlierStop、returned、bypassed。visits 统计所有到达，包含跳过和失败当次。failed 只表示目标曾失败，后续失败保留首次 outcome。任一断言失败立即终止。禁用时所有断言均跳过求值。

registration() 对生成器文件原始字节、按原序逐项去掉 truth 的列表、按原序仅保留 id 与 truth 的对象列表分别计算 SHA256。两组列表使用 UTF-8 紧凑 JSON，键排序，非 ASCII 字符原样保留，无末尾换行。登记文件为 results/brush_cases/registration.json。单测从 public 目录运行 python -B -m unittest discover -s tests -p test_brush_cases.py。全程无需执行 Java。
