# 继承图与声明关系的预登记

同一张图跨语言渲染，按图隔离校准与留出。课堂题仅使用几何名称，不编译或执行输入。先固定 [20 张手绘图](class_chart_cards.py)、[30 份 C++ 声明](virtual_class_cards.py) 及 [图评分](class_chart_study.py)、[成员评分](virtual_class_study.py)。两组独立评级，保留语法定位基线，分母固定。见 [通用计分器](site_panel.py)。

- `depth` 计算到根的最长显式父类路径的边数。`children` 计算本文件内直接子类的个数。两者以严格大于 2 演示项目策略。分别对应 CWE-1074 与 1086 在此范围内的条件事实。Java、JavaScript、TypeScript、TSX、ArkTS、Python、C++ 每种各 20 题，合计 140 个位置，只有 20 张不同的图。
- C++ `concreteBases` 计算直接非抽象基类是否多于一个。`parentDestructor` 检验直接子类存在且当前类的有效析构非虚。`virtualDestructor` 检验存在虚方法但没有有效虚析构。分别对应 CWE-1055、1079、1087。针对规则文字约定继承范围，不推断删除、分配、销毁可达或危害。每模型 10 题。
- 每模型、语言、分区均为 2 正、2 负、1 缺失祖先的保护题。位置必须整段命中，保留位置数、确定结果、错误、缺失、漏留、误留、未知与保护失败。仅可将完整阴性且证据复算通过的项移出专用队列。未标注的额外命中全部保留。课堂样本的比例不能外推。记录定位、求解、序列化成本，不按小样本时长选阈值。

## 公开回放

[固定 LLVM 文件](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/test/clang-tidy/checkers/cppcoreguidelines/virtual-class-destructor.cpp) 与同版本 clang-tools-extra/LICENSE.TXT 由使用者离线提供。[适配器](virtual_classes_public.py) 检查两者摘要，读取列首全部 37 条声明，含前向声明。对齐 CHECK-MESSAGES 中的行偏移、列、名称和三种诊断。24 条明确警告独立于 4 条 CHECK-MESSAGES-NOT，后者只禁止指定诊断。9 条未标注不补负例。忽略修复和备注指令。

以 [clang-tidy 声明策略](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/docs/clang-tidy/checkers/cppcoreguidelines/virtual-class-destructor.rst) 为单独的 `destructorAccess` 问题。原文件为主结果。事先发现宏命名空间使语法树含错，预登记第二项分区实验。全局前缀自身为第一区，各后续列首 namespace 分别保留此前缀和当前整个命名空间，其他区域以等长空白代替并保留换行。每行只在所属分区入账。两个口径各自保留完全相同的 28 条标签、解析失败、未命中、未决、错误与漏留，不相加。仅写出行号、摘要、分类及耗时。此文件属于可见的外部回放，不是盲测，不增加 CWE 计数。
