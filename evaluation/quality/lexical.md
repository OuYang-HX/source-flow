# 0.16 局部存储和求值时序

[逐组摘要](results/lexical/summary.json) · [历次逐位置结果](controls/lexical/attempts16.json) · [CWE 与语言矩阵](results/lexical/overview.csv) · [新增契约证据](results/lexical/coverage.json)

在 PR 已经选中一处表达式或写入时，可以分别问它能否正常求值、同一引用后续经历了什么写入、前后两次分支是否兼容。只按需读取显式提供的源码。原有规则、默认查询和 16 项常用集合保持不变。没有增加目标编译、运行、依赖安装或全仓扫描。

## 从一个选区开始

~~~python
from jstring import Inspector

source = """function caption(visible) {
  const panel = {active: true};
  const other = panel;
  if (visible) other.active = false;
  return visible || panel.active;
}"""
data = source.encode()
site = b"visible || panel.active"
lo = data.index(site)
view = Inspector({"Page.js": source})
answer = view.at("Page.js", lo, lo+len(site), facts="truth")["facts"]["truth"]
assert answer["verdict"] == "always-true" and not answer["assumptions"]

view = Inspector({"Page.py": 'len("字🌕")'})
size = view.measure_text("Page.py", 0, len('len("字🌕")'.encode()), required_unit="utf8-bytes")
assert size["facts"]["text_units"]["comparison"]["count"] == 7
~~~

字节区间为 UTF-8 左闭右开。已有 ast-grep 结果可以对捕获的完整表达式单独请求 `--facts truth`。Java 局部赋值时，`--facts use_paths` 选写入目标标识符。检查位移运算可用 `annotate --match --check-operator --facts shift_operands`。`inspect --start … --end … --facts text_units --text-unit utf8-bytes` 要求完整的长度运算。裸文本只能回答三种计量值。

- `truth` 按普通值的内建语义回答。如果只在正常完成的路径上成立，会明确附带 `normal evaluation`。所有路径均抛出、正常路径双向、出现不支持的副作用或超预算时，均不报告恒定方向。自由名称要有稳定值的前提。TypeScript 不使用类型诊断。没有证明调用一定发生、路径可达或实参来源。
- 按名称向前找最近的词法定义。遇到共享对象、解构、闭包捕获等才尝试按顺序重放局部状态。对象由分配位置标识，重绑定和改字段分开处理。Python 的解包先取得一层的所有值，普通 JavaScript 数组迭代按次序读取。Python 默认参数在定义时求值，ECMAScript 默认参数在初始化时求值。默认值不能代替调用者可以显式传入的实参。
- 返回的闭包需要有可证明的使用边界。允许直接读取私有对象上的标量，或在每次调用中先覆盖同一个字段再观察。提前调用、可疑别名外泄、依赖前次调用状态、读取隐式 `arguments` 和不明写回都可能导致未知。假定普通内建行为，无代理、用户重载、原型改写、并发修改和反射。
- 单次真值查询最多 2,048 个求值步骤、128 个状态、32 层表达式和 64 条证据。词法环境另有限制。重放局部存储与前置尝试共用查询预算。重复条件的 Java 首读分析最多 64 个槽位和 512 个分区步骤，先运行原始首读查询，仅细分仍然有歧义的情形。
- `shift_operands` 复用已完成的 `shifts`。补充分析只对 Go 做，在一个不可变快照中缓存最多八个函数的完整声明索引。更新快照后重新绑定。同一包的名称按语法节点读取，忽略关键字与名称之间的注释。显式输入的目录同时接受两种路径分隔符，区分大小写。平台相关位宽、被遮蔽的预声明类型和无法解析的导入保留未知。

## 首次结果和后续复测

[重放程序](lexical.py)在选定位置保存应答，再调用已锁定的评分器。下表的首次严格吻合要求方向和假设同时准确，保护项另计。一组报告公开后再次用其分析未解原因，就归入开发回归。不要把修复后的数字当成另一次盲测。

| 独立口径 | 位置 | 首次严格吻合 / 有方向 | 复测无条件 | 复测仅正常时 | 复测未决 | 双向或必异常保持未知 |
|---|---:|---:|---:|---:|---:|---:|
| [初始表达式](truth_oracle.md) | 599 | 346 / 402 | 326 | 76 | 0 | 197 |
| [正常路径](normal_paths.md) | 302 | 40 / 199 | 161 | 27 | 11 | 103 |
| [词法绑定](truth_bindings.md) | 708 | 193 / 523 | 415 | 108 | 0 | 185 |
| [复制和交换](truth_transfers.md) | 104 | 31 / 64 | 36 | 28 | 0 | 40 |
| [对象写入和规模变化](truth_heap.md) | 214 | 0 / 156 | 131 | 25 | 0 | 58 |
| [闭包求值时序](truth_closures.md) | 252 | 60 / 201 | 167 | 34 | 0 | 51 |

[历史记录程序](lexical_history.py)重新评分保存的预测。每个向量按冻结清单顺序索引，用 `orderSha256` 锁定顺序。`source` 缺失的中间构建只有应答摘要、状态向量和转移记录，没有对应提交。第一组用于开发。对象组同时保留 v5 回放和 v6 首次新增存储分析的 130/156。闭包组从 v9 的 60/201 到 v10 的 176/201，之后才加入重叠目标处理。

已知失败包括 v2 在词法组将 13 个必异常位置错误判为恒定，v3 达到 39 个。v4 修复这类误判，同时丢失初始组一项正常求值证明，v5 恢复。之后另用独立反例检查了无初始化的 `var`、函数表达式自名、NaN 身份、Python 模块名回退、JS 参数别名和闭包写回。见[顺序测试](../../tests/test_truth_store.py)、[捕获测试](../../tests/test_truth_closure.py)和[快照测试](../../tests/test_lexical_cache.py)。这些回归按机制归类，不把变体当成独立统计样本。

[首读路径](repeated_guards.md)有 184 次写入，其中 94 项可定向。直接 `uses` 判定 25 项，`use_paths` 判定 88 项，增加 63 项，未丢失原定向结果。90 个混合项均保留。首读和停止位置集合完全吻合 177/184，剩余七项缺少完整集合。原有基础组可定向项从 191/193 到 193/193。这里只评估首次事件，不据此自动移除送审项。

## 外部夹具

[原始协议与固定文件](paired_lint.md) · [补充 TypeScript 协议](extra_conditions.md)

| 已发布的上游测试 | 观察到的证据 | 未决与限制 |
|---|---|---|
| [Go shift](results/lexical/lint-go-scores.json) | 33 个有数值标签的位移均匹配，含 16 个复合赋值。原查询均未定向 | 另外 15 个只有告警的仍未知。39 个静默位置保留 |
| [Pylint](results/lexical/lint-python-scores.json) | 29 个 W0125 中 15 个有无条件方向，14 个未知 | 22 个静默位置中 4 个有方向。R0133 单列。上游未提供真假方向 |
| [ESLint](results/lexical/lint-eslint-scores.json) | 145 个单判断告警中，68 个无条件、18 个带前提、59 个未知 | 156 个静默用例中 13 个无条件、1 个带前提。6 个多判断告警和 7 个派生选点另列 |
| [typescript-eslint](results/lexical/typescript-score.json) | 293 例共 724 个查询位置。方向和范围完整配对的 12 个均未知。仅起点唯一配对的 60 个中 18 个同向，42 个未知 | 另 23 个有方向的诊断无法配对。静默组 384 个位置中 53 个有无条件方向 |

前三组按原文和等长注释掩码分别回放，完整应答及投影的变化数均为零。上游配置、标签粒度和本地问题有差异，静默位置可能也有确定方向。不能把静默视为真负例，不能把未知等同漏报，也不能从以上计数推导真实项目的精确率。

## CWE 计数边界

[矩阵](results/lexical/overview.csv)含 957 个现行编号和 11 种语法。108 个编号有练习，849 个没有。逐格为 666 个语法例对、6 个 Java 场景评分、89 个补充事实、263 个所选构造不适用和 9,503 个空缺。MITRE 明列语言的 391 格中还有 313 格空缺。`python -B -m evaluation.quality.catalog 135 Rust` 可查当前版本的离线证据。

- [文本单位](units_of_text.md)共 220 份源码、268 次请求，222 项计量匹配，46 项保护。只有 72 个有指定单位的长度运算计入 CWE-135，八种语法中合计 26 个数值不同、24 个单位相同、22 个单位不同但数值相等。
- [整数扩展](extension_oracle.md)共 459 个位置，331 项加宽与位模式匹配，128 项保护。每处分别对照两种外部格式，占 662 个契约观察。排除转换模式本来相同的 331 项和仅部分输入产生差异的 77 项。剩余 85 个位结果确定不同、169 个确定相同。要求符号扩展却实际补零归入 CWE-192，要求补零却实际做符号扩展归入 CWE-194。每个语言和编号的组合必须都有可确认的正反例。
- [Go 数值小组](go_integers.md)在 63 处由 17 项精确提升至 44 项，19 个控制均未知。没有将其算成新的 CWE。没有改写语法规则或历史场景评分器。

## 成本和复现

同一 Linux 主机交替运行 8 对独立进程，每进程预热后测 3 轮。两侧全部应答摘要相同才报告耗时。下表是每批毫秒，机器负载、解释器和垃圾回收都会影响结果。

| 工作负载 | 基线中位 / P95 | 本次中位 / P95 |
|---|---:|---:|
| 100 个位置的增量检视 | 22.065 / 28.072 | 21.911 / 26.728 |
| 300 个位置的状态和约束，首次 | 145.409 / 165.156 | 145.673 / 163.806 |
| 300 个位置的可达性，首次 | 131.289 / 153.308 | 130.333 / 143.121 |
| 87 个 Go 位移，首次 | 51.009 / 54.181 | 8.137 / 10.600 |
| 同一快照下重复位移查询 | 48.393 / 50.930 | 1.560 / 2.250 |
| 72 次指定单位请求，首次 | 3.691 / 4.456 | 2.702 / 3.564 |
| 同一快照下重复请求单位 | 1.968 / 2.112 | 1.077 / 1.218 |

[前三项](results/lexical/timing-lexengine.json)对照 0.15 提交 `b3b4f8f`。[后四项](results/lexical/timing-lexical-final.json)对照同一开发周期缓存优化前的 `3f2d3be`。这些时间不含 git 差异查找、规则扫描或模型检视。

~~~sh
python -B -m unittest tests.test_quality_lexical tests.test_truth_store tests.test_truth_closure
python -B -m evaluation.quality.lexical --out "$work/local"
python -B -m evaluation.quality.lexical --fixtures "$fixtures" --out "$work/current"
python -B -m evaluation.quality.lexical_evidence "$work/first" "$work/advanced" "$work/contextual" "$work/current" --out "$work/facts.csv"
python -B -m evaluation.quality.benchmark "$release15" .
python -B -m evaluation.quality.lexical_probe "$before_cache" . "$fixtures/fixtures/go"
~~~

命令从项目根目录运行，输出目录须空。首条重放无需下载。完整对照在 `$fixtures/fixtures/{python,go,eslint}` 使用[固定夹具](paired_lint.md)，在 `$fixtures/ts` 使用 [TS 源文件和许可](extra_conditions.md)。只解析，不执行、导入或编译夹具。前三期证据按[0.15 说明](contextual.md)用同一引擎重建。不同版本的引擎摘要不能合并。计时独立保存，公开的[逐格证据](results/lexical/facts.csv)只使用通过一致性检查的结构化结果。
