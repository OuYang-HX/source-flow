# Qilin 教学别名断言的独立预登记

只读 [Qilin 微型测试](https://github.com/QilinPTA/microben/tree/92851612b0a41a6c979efb2d6caac3b282a45077)，固定 [上游引用的提交](https://github.com/QilinPTA/Qilin/tree/f93367eb8045ac437c22b55688cd3433f4a535a6)。不构建、不加载、不运行 Java。不在本仓分发上游源码。

- 输入为 `src` 全部 94 份 Java，含唯一的 [Assert 定义](https://github.com/QilinPTA/microben/blob/92851612b0a41a6c979efb2d6caac3b282a45077/src/qilin/microben/utils/Assert.java)。相对 POSIX 路径到原始字节 SHA-256 的紧凑键排序 JSON 的 SHA-256 固定为 `aa97aeae64db1947be3fb28571b0e29b1552c3462cbbb38ce7ee1ded493ef306`。
- 每份独立试题只配同一份辅助定义。Tree-sitter 取具有明确接收者 Assert 的两个标记方法的完整调用。标记名统一等宽替换为 `observeQ`，保留字节偏移，注释除换行外按字节留空。辅助定义只保留一个同名观察入口，将另一个声明等宽改名。所有公开方法名均从相同位置调用，不将原始标签传入求解器。记录替换后文件摘要。在替换后的源码用 ast-grep `kind: method_invocation` 重新定位并核对字节。原本带标签的 148 个位置不因漏定位、不认识操作数、无法解析条件或超预算而缩小分母。其他调用不参与评分。
- 用 `src/qilin/microben/` 后的父目录作为家族。家族名 UTF-8 的 SHA-256 视为大端无符号整数，除以 3 余 0 的家族全部留出。固定校准 91 对（63 可能别名，28 分离），留出 57 对（31 可能别名，26 分离）。留出家族为 context/collections、context/obj、core/field、core/global 和 flowsens。分区只依据目录，不参考解答。开发只用校准分区的聚合缺口和另写的教学题。确定候选版本后再统一回放留出，之后该集合只作回归。不为上游路径、名字、答案或用例添加逻辑。
- 旧基线采用现有 PointerBench 的 `aliases` 和 `identities` 两种可见变量映射，各自独立，冲突和不能对应变量的位置保留未知。合并时一边未知则采用另一边，已知相反则为未知。候选独立从给定入口追到所选观察调用，追踪传入的引用。显式观察为无副作用的两个引用参数操作，只以正常到达的引用对判定。无到达、空对象、缺少外部语义或预算不足均不得解释为分离。默认不改变旧基线。
- 按上游方法名分别报告预测可能重合、分离、未知。may、must 对应可能重合，distinct 对应分离。不把 may 当作一定重合，不从未知推断正确性，分开表述已解矛盾和留队。按目录分区、表达式形态和全部位置统计；记录旧正确项退步、原先未知新增结果、引擎时间及两平台一致性。公开教学标签不保证覆盖实际运行时语义，不增加 CWE 数量。
