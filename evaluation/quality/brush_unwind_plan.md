# 画笔的异常退出义务

预先登记[处理器](brush_unwind_cards.py)、[清理块](brush_finally_cards.py)、[语法适配](brush_unwind_sources.py)与[独立解释](brush_unwind_study.py)。每组各 12 道校准和 12 道留出题，每半组各 5 项保留、5 项排除和 2 个保护项。C++ 只做处理器，Java、Python、JavaScript、TypeScript、TSX、ArkTS 两组都做。共 312 个选点，语法变体共用逻辑标注。

按两个形参各自为零及非零的组合追踪选中画笔的释放义务。普通题至少有一种取得后出现显式抛出的情形，所有未释放路径均需经历抛出。对齐每行是否取得、释放、终点类型、抛出、捕获、返回及清理块进入和结束的次序。只假定直接操作按约定正常结束。未标注调用一律保留。此处支撑的 [CWE-460](https://cwe.mitre.org/data/definitions/460.html) 条件只涉及明确建模的退出，不推测其他调用、运行库或析构行为。

分别运行 `python -m evaluation.quality.brush_unwind_study --capture NEW`。对照宽定位和现有普通退出合同，后者只删除 `exits` 字段，保留输入和分母。
