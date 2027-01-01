# 纸带对象与返回位置

[24 张图](paper_region_cards.py)在 C 与 C++ 中各渲染一次，冻结[整条 return 的定位、计分与复核](paper_region_study.py)。仅在显式提供的纯源码练习上分析。两组独立，各模型每种语法 2 正 2 负 2 个应保留的未知。参数 x 和 y 的输入顺序为 00、01、10、11。对每道常规题核对 4 个位置的匹配位以及整段语法定位。记录所有额外命中、耗时、移出与保留的标注、漏留、误留和保护失败。

- `automatic` 追问返回的地址是否来自当前过程的自动存储对象，作为 [CWE-562](https://cwe.mitre.org/data/definitions/562.html) 的有界声明证据。存储期不等同实现中的具体物理布局。参见 [C 存储期](https://en.cppreference.com/w/c/language/storage_duration.html)与 [C++ 自动存储期](https://eel.is/c++draft/basic.stc.auto)。
- `element` 要求返回地址恰好落在原数组的实际元素内。按此契约，将尾后位置作为 [CWE-466](https://cwe.mitre.org/data/definitions/466.html) 的一种范围偏离。允许尾后哨兵的接口不适用。根据 [C++ 指针运算](https://eel.is/c++draft/expr.add)，形成尾后位置与读取它有不同的语义。任何一步超出含尾后的范围就停止推断。禁止依赖后续算术抵消。

## 公开回放

[LLVM 固定版语法练习](https://github.com/llvm/llvm-project/blob/87f0227cb60147a26a1eeb4fb06e3b505e9c7261/clang/test/SemaCXX/return-stack-addr.cpp) 和同版 clang/LICENSE.TXT 在本地校验，不执行源码或内嵌指令。[计分器](paper_region_public.py) 只读未带版本条件的明确警告和明确无警告注释。45 个 return 中，24 条地址警告对应 23 个位置，另有 1 个引用警告和 4 个明确无警告位置，共 28 个。两个未关联 return 的注释单列。版本条件、附注、错误及未标记行均不作阴性。按类型报告，关联同一返回的多条断言只比较一次对象类别，不要求复现诊断文本。

整文件语法树预检含错误。主结果保留全文件，第二视图将 29 个顶层函数逐个连同先前普通全局声明放入等长空白背景，保留全部换行和偏移。若不在上述范围、未命中、依赖缺失或不能确认，保留未知。两种视图各自保留 28 个位置。枚举整型输入 0、1，记录能在有限域内确认的证据，不推断其他输入。公开文件是可见的条件对照，不计为独立留出或新增全量 CWE 证据。
