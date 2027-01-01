# 十种语法的 JSON 实参检查

[合并报告](ink_json.md)给出各问题的定义、输入域与对照组。
[这组证据](results/ink_json_fixed/layer.json)只涉及调用实参。
使用[调用规则](results/ink_json_fixed/calls.yml)选择 500 个位置，400 项常规判断与标注相符，100 项保护输入保留未知。

- [原始定位结果](results/ink_json/checks.json)保留 C 的 50 个缺失位置。
- [仅调整 C 语法上下文](results/ink_json_fixed/locator/checks.json)后，42 项常规输入仍为未知。
- [补齐字面量分析](results/ink_json_fixed/checks.json)后，沿用相同坐标核对判断及分支证据。

[定位对照和复现](ink_json_locator.md)说明了两次变更如何隔离。[公开语料结果](results/ink_json_fixed/public.json)单列，未计入教学题或跨语言计数。
