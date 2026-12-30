# 在选定调用上区分声明和实现

0.30 沿用纯源码工作流。只需传入本次快照和选中位置，不运行被测程序。`inferred_constraints` 对 Java 调用补充接收者和实际方法的定位。另增加四个按需问题。默认 PR 查询和评分策略不变。

最重要的负结果是[固定算术对照](#哪项实验没有改善送审量)。更复杂的推断能解出一些孤立的调用，却没有在这批教学语料里进一步减少送审量。不要因此把它加到每一个候选点上。

## 如何提问

```python
from jstring import Inspector

text = "def paint(x):\n    return isinstance(x, int)"
view = Inspector({"tone.py": text})
report = view.assess(
    "tone.py", 0, len(text.encode()), fact="type_partitions",
    contract={"axes": [["bool", "int", "str"]], "accepted": "010"},
)
result = report["facts"]["type_partitions"]
print(result["trueBits"], result["acceptance"]["extraWitness"])
```

结果为 `110 ['bool']`。给定顺序是布尔、整数、字符串。Python 的 `isinstance(x, int)` 同时接受布尔值。预期只接受整数，因此多接受了一个类型。缺少预期集合时只列出行为。类型域必须由调用者给出。其他公开问题使用 `view.at(file, start, end, facts=...)`，选区按 UTF-8 半开字节区间给出。

| 查询 | 选区与边界 |
|---|---|
| [inferred_constraints](../../jstring/receiver_calls.py) | Java 完整方法调用或表达式，查正常返回时比整数类型更窄的范围。可返回调用、接收者、类型、实际方法声明及返回位置 |
| [guard_effects](guard_effects.md) | Java 静态方法或其中的受支持表达式，按小规模输入列出短路与局部整数改写 |
| [object_relations](object_relations.md) | Java 语句后的对象身份关系，投影到影响身份的布尔维度。未证实的对象对保留未知 |
| [type_partitions](type_partitions.md) | Python、JS、TS、TSX、ArkTS 完整函数，调用 `assess` 并给出有限原始类型域 |
| [query_outline](query_outline.md) | SQL 精确顶层 SELECT。只列直接关系、连接和子查询位置，内部结构继续使用原有递归接口 |

Java 处理遵循 [JLS 6 的名称规则](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.5.2)和 [JLS 15.12 的方法选择规则](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12)。名称可以指向局部量、参数、字段或类型。声明的类型决定重载选择，已证实的分配可以在该签名上确定运行时实现。读取别名时使用当时的定义。普通赋值仅在所在块确实支配使用点时才可取用。静态方法可通过值为空的引用限定，明确为空的实例调用不给正常返回值。按有效 Java 和正常返回路径解释。遇到不确定的导入、开放覆写或不支持的祖先关系就保留未决。查找限制包括 16 层局部传递、8 个继承层次和 32 个继承方法候选。没有完整的 Java 类型检查、类路径或运行时分派环境。

## 首次结果与复查

两组为分别登记的中性手写源码。正反文件顺序、相反查询顺序和同视图重复读取均不增加分母。评分用答案、值的完整性与目标和返回位置，具体见[第一组](receiver_transfer.md)及[第二组](receiver_sanity.md)。未知、错误肯定、范围过宽和非法调用分开处理。

| 可判位置 | 旧基线 | 封存首答 | 集成复测 | 保护项 |
|---|---:|---:|---:|---:|
| [普通调用](results/receiver_transfer/README.md) | 21/118 | 95/118 | 118/118 | 与下一行合计 39/39 |
| 扩展调用 | 2/29 | 8/29 | 25/29 | 同上 |
| [新一组名称冲突、改写和合流](results/receiver_sanity/README.md) | 2/101 | 36/101 | 36/101 | 12/12 |

第一组最初新增 81 个准确位置，同时丢了 1 个。单类型导入和同包类型、按需导入的优先级需要一起处理。修正后 23 个旧结果全部保留。另有一个非空返回类型的方法只有空返回语句，首版未决但多给了方法标记，新增方法体检查。**143/147 是看过第一组后的回归结果**。第二组在修正后才独立开封，65 个可判位置未决，包括全部 10 个多实现位置，其中 9 个需要多个值。两个集合内的变形和多处选区也有相关性。首答的原始构造器保留在压缩档中，可读副本只去掉文末空行。

[历史比较](projection_evidence.py)核查 310 份观察。最早 280 份中的 236 个位置增加了证据，没有移除已有位置或改变旧分数。调用组的 8 份中 4 份变化。分派组从 214 到 222 再到 224 个精确位置，另有 9 个过宽、43 个未决和 64 个保护。重载、调用适用性和返回证据的分数不变。重载组在较早的 280 份中也出现，不能叠加计算。0.29 的 22 份观察逐字节相同。保留[首次](results/projections/transitions-first.json.gz)、[修订](results/projections/transitions-revised.json.gz)、[集成](results/projections/transitions-release.json.gz)的变化明细。

| 另行核对 | 原观察 | 补充事实 | 仍有限制 |
|---|---:|---:|---|
| Java 条件写入 | 可比整数问题 0/23 | 20/23 → 23/23 | 72 项严格评分 67 → 70，手工记录的逻辑或次序争议和破损源码形状差异仍算失败 |
| Java 对象关系 | 27/40 | 40/40 | 20 个范围保护，额外输入维度可能增加成本 |
| SQL 外层 | 53/74 | 74/74 | 30 个保护，公开入口有 9 处未决理由变化，未推断嵌套语义 |
| 有限类型 | 新接口 | 81 个正向观察和 102 个保护 | 183 项中公开查询与直接接口一致 175 项，5 项只走内部参数，3 个不合法公开请求被拒绝 |

## 有多少项新证据

[全部 957 个编号](results/projections/overview.csv)中 186 个有至少一项练习。6 个有单独的 Java 语料计分，101 个只到条件事实，79 个只到语法样例，771 个仍开放。11 种语法共 10,527 格，[分类](results/projections/census.json)为 666 个语法例对、6 个独立语料格、596 个条件事实格、263 个范围外和 8,996 个待验证格。没有把同类项、父项或其他语言连带算入。

| 新增条件性练习 | 编号 | 有偏差 / 满足约定 | 独立控制 | 新增格 |
|---|---|---:|---:|---:|
| [状态与继续执行](status_exercises.md) | 392、705、754 | 120 / 120 | 120 | 30 |
| [双序列协作](shared_exercises.md) | 362、821、1250 | 120 / 120 | 160 | 30 |
| [指定输入类型](type_exercises.md) | 1287 | 20 / 20 | 35 | 5 |

前两组在 0.29 已能得到相同答案。新增的是经独立评分的证据。第三组使用新的类型能力。三组共 520 个方向判断与给定契约一致。315 个额外控制中有 70 个保护项保留未决。行为由绘图课堂的显式状态通道、角色、协作调度或有限类型域定义，不证明生产系统有对应弱点。语法匹配触及全部 5,990 个必要位置，另有 2,382 个未标注候选。每个位置可被多个问题复用。**260 个负例仍全部保留**，准确回答条件问题不自动触发送审过滤。

## 哪项实验没有改善送审量

在 [NIST Juliet Java #111](https://samate.nist.gov/SARD/test-suites/111) 固定的 28,881 个测试、46,177 个文件、590,494 个原始捕获上，对照[两个取值提供方](inference_replay.py)。使用 0.29 的同一个引擎快照，旧臂为有作用域的整数解释，另一臂复用已经存在的应用推断。两臂仍给出原先的 state 和 constraints。没有修改语法规则、标签、动作、合并或打分。它不测本页新增的接收者解析。两台 Linux 和一台 Windows 上两臂得到相同输入与逐例台账，两个评分策略的变化清单都为空。[合并结果](results/projections/providers.json)和[分层明细](results/projections/provider-compare.json.gz)保留全部分母。

| 六类守卫策略 | 送审 | 正例保留 | 负例保留 | 正例漏掉 | 负例排除 |
|---|---:|---:|---:|---:|---:|
| 语法基线 | 47,669 | 13,592 | 34,077 | 0 | 1,693 |
| 既有可选解释 | 39,891 | 13,592 | 26,299 | 0 | 9,471 |
| 更换取值提供方 | 39,891 | 13,592 | 26,299 | 0 | 9,471 |

相对语法基线少 7,778 项，收益来自此前的[位宽和作用域实验](numeric.md)。后两行误报率均为 73.52%，精确率 34.07%。只看点位而取消原有分组保护，仍会丢 25 个正例。本次实验不更改默认策略。两臂各完整运行一次，单次耗时（秒）为 Linux A 417.525 → 469.957、Linux B 713.004 → 786.019、Windows 1,148.554 → 1,381.639。Linux B 顺序相反。应考虑共用主机的负载，不能从三个单次样本估计一个稳定的速度比。

另有一次[无标签整数操作数统计](results/projections/lattice.md)，只看输入表达式、声明、守卫、输出证据和动作。基本策略中 46,876 个整数观察有 39,134 个最终保留、7,742 个消解。起初可消解但经分组或长度守卫复核后仍保留的 754 个已含在 39,134 个中。20,546 个保留位置只有类型全域，其中 8,668 个虽在支配条件中出现同一声明，未必在读之前仍有有效约束。按操作数统计不能换算成场景收益。[匿名总数](results/projections/lattice-summary.json)和[独立核对档](results/projections/lattice-census.tar.gz)另存。

## 性能与复验

默认模拟 PR 在同一台 Linux 上交错跑 8 组共 192 对，输出摘要一致。中位数 22.054 → 22.029 毫秒，P95 为 26.431 → 27.184 毫秒。附加问题分开计量。每行是各轮中位数和各轮 P95 各自的中位数，单位微秒。接收者查询交换进程先后、题组与方向跑 16 轮，含进程内首次加载。其他按需问题交错 12 轮，问题和输出量可以不同。

| 旧查询 → 新查询 | 首查中位数 | 首查 P95 | 重复中位数 | 重复 P95 |
|---|---:|---:|---:|---:|
| 接收者第一组 | 440 → 645 | 703 → 1,057 | 15 → 19 | 22 → 31 |
| 接收者第二组 | 538 → 682 | 1,035 → 1,134 | 16 → 17 | 25 → 29 |
| 推断范围 → 条件写入 | 438 → 391 | 679 → 679 | 20 → 27 | 26 → 71 |
| 对象路径 → 对象关系 | 857 → 1,060 | 10,224 → 10,627 | 48 → 48 | 83 → 1,760 |
| 递归查询 → 外层结构 | 183 → 135 | 2,759 → 2,234 | 109 → 54 | 1,416 → 1,327 |

接收者首查成本有上升。对象关系的重复查询尾部退化明显，尤其是不能完整缓存的长结果。58 个对象视图的 Python 活跃分配合计 5,823,122 → 5,968,119 字节。`tracemalloc` 单独采集，未计入查询时间，无法衡量全部原生内存。留存原始样本和公开结果，不强制将补充问题加入常规审查。

复验使用 [0.30 的引擎提交](https://github.com/OuYang-HX/source-flow/tree/5b8ca97770534ad7a614231dc8103c13b196bf99)及本页随附评分工具。[核对单](results/projections/verification30.json)记录三机实测版本和每份原始观察的 SHA-256。引擎快照三机各通过 2,506 项单测，无跳过。公开证据的校验可离线运行，完整重采另需预登记的 ast-grep、语法包和[前一阶段目录](finite.md)。不得重复使用已有输出目录。

```sh
python -B -m unittest discover -s tests -p test_projection_release.py
python -B -m evaluation.quality.catalog 1287 python
python -B -m evaluation.quality.projections --out current
python -B -m evaluation.quality.projection_evidence previous-finite current
python -B -m evaluation.quality.invocation_cost --trees previous-tree current-tree --out clocks.json.gz
```

用 0.29 的受信工作树和本页的 `inference_replay.py` 复验取值提供方。分别对 `scoped` 和 `application` 执行 `python -B -m evaluation.quality.inference_replay run <variant> --juliet <zip> --out <dir>`，再执行 `python -B -m evaluation.quality.inference_replay compare <scoped-dir> <application-dir>`。一律在教学源码归档上做纯静态观察。
