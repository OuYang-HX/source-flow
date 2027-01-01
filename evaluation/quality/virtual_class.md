# C++ 有效虚析构与抽象性

使用 `--match --facts class_hierarchy --contract '{"model":"virtualDestructor"}'` 查询一段完整的 `class` 或 `struct`。复用[类图](class_chart.md)与原有声明解析。沿边继承虚函数槽及未实现的纯虚槽，普通覆写解除同槽义务。派生析构函数即使省略 `virtual` 也会覆写基类虚析构函数，参见 [C++ 虚析构规则](https://en.cppreference.com/w/cpp/language/virtual.html#Virtual_destructor)。因此不把省略关键字当作 CWE-1045 的 C++ 证据。

| model | 在这些假设下返回 present 的条件 |
| --- | --- |
| `concreteBases` | 直接非抽象父类超过一个 |
| `parentDestructor` | 有直接派生类且当前类有效析构非虚 |
| `virtualDestructor` | 有效虚方法存在且析构非虚 |
| `destructorAccess` | 非 final 多态类的析构为私有、受保护虚析构或公开非虚析构 |

最后一行参考 [LLVM 检查说明](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang-tools-extra/docs/clang-tidy/checkers/cppcoreguidelines/virtual-class-destructor.rst)，与其他三项分开报告。只分析普通声明，默认隐式析构公开。限定为无参 void 普通方法、简单字段和析构声明。最多 256 条方法记录。不同子对象共享基类、虚继承、无法核实的覆写、宏、超出支持的签名或类作用域均可能未决。此处不分析销毁路径、对象使用、链接或编译有效性。

[冻结练习](class_hierarchy_plan.md) 的 30 份声明有 12 阳、12 阴、6 个未提供完整基类的保护位置。两组分开各 12 个常规结果正确，3 个保护位置未知。共移出 12 个阴性，漏留 0，7 个额外语法命中仍保留，完整队列 37 → 25。一次 Linux [记录](results/virtual_class/checks.json) 定位 14 毫秒，检视 30 毫秒，专用队列与上下文 8 毫秒。用 `python -m evaluation.quality.virtual_class_study` 重放。只表示已验证的受控条件。

## LLVM 公开回放

[固定输入与评分](class_hierarchy_plan.md) 采用 24 条警告和 4 条禁止特定诊断的断言。两个视图共享相同分母。适配器初版只接受普通类名，两条警告包含特化名，校验改为同时核对主声明和非注释区出现的特化名，未移除标签。可将固定版本的 clang-tools-extra/LICENSE.TXT 和 virtual-class-destructor.cpp 放入同一目录后运行 `python -m evaluation.quality.virtual_classes_public RAW output.json`。只解析源码，不运行工具链或测试文件。

| [0.187 原始结果](results/virtual_classes_public/flat.json) | 警告相符 | 警告未决 | 禁止项相符 | 禁止项未决 | 错判 | 漏留警告 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 整文件 | 0 | 24 | 0 | 4 | 0 | 0 |
| 保留全局依赖的分区 | 16 | 8 | 0 | 4 | 0 | 0 |

宏段导致整文件解析失败，28 处均留审。分区仅对普通声明给出结论，仍保留 28 处。四个禁止项未能求解，不能据此估计阴性准确率。未标注的九处没有参与精度计算。
