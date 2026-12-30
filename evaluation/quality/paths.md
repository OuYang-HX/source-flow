# 0.27 · 来源路径、首次读取与声明证据

对 PR 中语法规则选中的位置，优先问最小的问题。以下查询按需启用。课堂语料只做源码解析，不编译、不执行。默认的 16 项事实、之前登记的 Java 规则和送审策略均未改动。

```python
from jstring import Inspector

text = "int mix(int hue){return hue;} int draw(void){int n=8;return mix(n);}"
start = text.encode().index(b"hue")
view = Inspector({"tile.c": text})
facts = view.at("tile.c", start, start+3, facts="callers,argument_sources")["facts"]
for path in facts["argument_sources"]["paths"]:
    print(path["terminal"]["kind"], path["terminal"]["site"]["byteOffset"])
```

[直接边](argument_sources.md)描述一个实参绑定到哪里。`argument_sources` 还能把函数里的读点接到局部赋值和上层实参。路径可能在调用结果、表达式、开放参数、循环或预算处停止。找到一个常量来源，不足以确定整个表达式或其他调用方的值。

## 能力与代价

| 观察 | 冻结分母 | 结果和限制 |
|---|---:|---|
| [C、C++、Go 和 Rust 传值](native_sources.md) | 66 个开发快照 | 84/88 条路径、62/90 条形实边。`callers` 有 90/90 条边。4 个压力快照在深度上限停止，不能用新查询取代直接边 |
| [独立留出](results/paths/native_sources_holdout.json) | 49 个快照 | 69/69 条路径，97/97 个前缀，45/45 条边。17 个闭合，32 个开放，无多余路径。已启封的语料以后只作回归 |
| [局部写入](local_uses.md) | 331 个选区 | 239 个有首事件证明，包含此前的 202 个，另有 92 个未知 |
| [重赋值与到达定义](local_slots.md) | 316 个选区 | 225 个完整，旧查询联合匹配 208 个，增 17 个。73 个汇合读取，91 个保护项均未决 |
| [分支结构](switch_routes.md) | 216 个选区 | 167 个完整，32 个仅可确认默认标签，17 个未决。31 个空组分列 |
| [嵌套转移](switch_nested.md) | 338 个选区 | 原有直接证明 40 个，现有 254 个，另有 48 个需假设内部调用正常返回、36 个保护项。首组 216 个原有响应保持一致 |

`local_slots` 选直接写入的标识符。`status` 描述从完成该写入起沿受支持的结构路径，原值是否可能先于覆盖或离开而被读到。`firstUses[].reachingDefinitions` 记录同一声明在该读点可能看到的定义，可能包括绕过所选写入的路径。不能据此自动删代码。316 次查询的独立观察中，首次合计中位 84.294 → 97.440 毫秒，重复 18.725 → 9.485 毫秒，完整输出 81,850 → 265,800 字节。PR 摘要只含数量、状态和绑定类别。

嵌套组首次中位 48.37 → 237.28 微秒。旧实现经常在建图前就停止。原有 216 项的首次中位变化是 171.18 → 171.67 微秒。`underNormalCalls` 是独立前提下的附加答案，主结果仍为未知。

## 外部样例的迁移结果

这两组沿用已知教学语料，不能与历史 6 类独立计分合并。正负标签、语法锚点和支持范围都保留在[历史归档](results/paths/observations.json.gz)中。未解决的候选仍须复核。

| 场景与直接策略 | TP | FP | FN | TN |
|---|---:|---:|---:|---:|
| [Java 478、484](switch_trial.md) 的原始语法队列 | 34 | 60 | 0 | 0 |
| 同组既有控制流证据 | 34 | 0 | 0 | 60 |
| 同组 `switch_routes` 首轮和复测 | 34 | 2 | 0 | 58 |
| [Java 563](uses_trial.md) 原始队列及 `local_uses` 保留策略 | 152 | 492 | 62 | 2 |

- 478、484 有 34 题、94 个场景、104 处语法位置。新查询让 2 个负场景回到队列。严格起始行命中 0/34，整段重叠 34/34。即使课堂嵌套组通过，也没有消除本组退步。
- 563 的 1,156 个位置只有 14 个符合纯局部限制，都不在原标注行。426 条标注中 302 条没有锚点，124 条在准入范围外。不能按这 14 个位置报告定位精度。补充 PMD 资料中的 12 个唯一写入，`local_uses` 首事件匹配 11 个，旧 `obligations` 有 12 个。只给该试验原定查询计分。
- [LLVM 声明练习](copy_policy.md)有 39 个候选类，36 个符合前提，其中 72 个复制声明判断和 20 个显式移动位置匹配，3 个类保留。上游未指定项目的复制政策。[SQLFluff AL08](projection_names.md) 原始 8 例，5 个警告、1 个静默和 2 个排除项。SQL 输出同名不一定违反约定。
- [C++ 析构](destructor_dispatch.md)核验 169 个选区，含 32 个保护项。基类析构为虚函数时，子类继承的虚语义不能由关键词缺失否定，不以此填入 1045。

## 按声明查询

- `doc_bindings` 检查[局部文档对应关系](doc_bindings.md)，不分析自然语言质量。本轮还允许对 ArkTS 顶层普通函数使用明确约定的 JSDoc 风格。`serialization_methods` 核对 [Java 写出的声明](serialization_methods.md)。只判断形状，不能保证方法行为。
- `copy_policy` 接受 `view.assess(..., fact="copy_policy", contract=...)`。`members` 是 1 到 32 个字段标识符范围，每项有 `start`、`end` 及 `constructor`、`assignment` 两个允许列表。元素形如 `{"form":"deleted","status":"deleted"}`。相互冲突的要求或缺少策略都保留未知。162 个课堂选区里，36 个满足、108 个偏离、18 个未决。
- [架构文档](component_roles.md)明确指定数据操作、管理组件和适配层。按实际调用位置和声明位置复查，只给明确的契约打分，不能从模块名推断业务分层。

[语法选择器](results/paths/anchors.yml)在 257 个单文件输入上返回 384 个位置。266 个要求的位置均到达，118 个未标注位置不进入准确度。使用 204 个声明问题和 34 个既有架构快照，架构中有 27 个条件判断、7 个保护项。声明首次 192 个条件判断、12 个未决。支持普通 Java 字段后未决剩 3 个，允许普通方法声明已知异常类型后剩 0 个。两次改动前的原始输出均归档。问题在初版实现后编写，属于开发回归。

[新计入的 23 格](results/paths/coverage.json)来自 1057 和 1105 的 Java、Python 声明角色，1059 的十语法局部文档存在性，1066 的 Java 指定写出方法，1098 的 C++ 指针字段显式复制约定，1112 的七语法执行选项记录。最后一项由项目事先指定某个形参接收运行选项，仅检查本地参数标签。未证明命令行解析或完整执行文档。以上条件判断都保留复核，不抵消独立计分中的误报。

[累计表](results/paths/overview.csv)对 957 个现行编号逐行列出 11 列。79 个只有语法练习，78 个具备专项事实，6 个有独立场景计分，794 个待验证。全部 10,527 格含 666 个原始语法例对、366 个专项事实、6 个计分格、263 个已说明的构造边界、9,226 个待验证格。

## 复查

- [登记文件](paths_lock.json)分别记录历史和本次协议。`paths.historical()` 验证压缩包与每个原始分片的摘要再还原 51 份记录。用 [完整性测试](../../tests/test_paths_release.py) 可离线重算关键数据。
- 候选在两台 Linux 和一台 Windows 上各通过 2,255 个测试，零跳过。[三机记录](results/paths/verification27.json)包含 25 份结果摘要，另有 [260 份旧证据](results/paths/equivalent27.json)按明列的版本字段对齐。`state` PR 192 对，首次中位 21.230 → 21.145 毫秒，P95 为 25.588 → 25.234 毫秒。
- 完整重跑需要 [0.19 夹具](selected.md)的 `cpp`、`java` 子目录、[SQLFluff 原文件与许可](projection_names.md)、[Java 教学压缩包和 ast-grep 环境](../cwe/catalog.md)。只读文件，不执行其中的程序。生成结果必须写到新目录。

```sh
python -B -m unittest tests.test_paths_release tests.test_path_interfaces
python -B -m evaluation.quality.catalog 1059 rust
python -B -m evaluation.quality.paths --out work/paths --fixtures "$FIXTURES" \
  --sql "$SQLFLUFF_AL08" --archive "$JULIET_JAVA_ZIP"
```
