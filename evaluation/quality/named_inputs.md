# 核对绘图调用中的键约定

## 预登记

只检查给定直接调用中的书面参数。调用者明确提供声明、形参、必填和可选键，以及是否封闭、是否禁止重名。分析既不查找外部框架，也不推断未声明的要求。键存在与否独立于值，写出的 `undefined`、`null` 或 `None` 都算出现。

[233](https://cwe.mitre.org/data/definitions/233.html)、[235](https://cwe.mitre.org/data/definitions/235.html) 和 [236](https://cwe.mitre.org/data/definitions/236.html) 仅用于区分参数缺失、同名数量超过约定和不支持的名称等概念。本实验没有任何实际系统、错误处理策略或后果标注，结果不得计作这些条目的覆盖。

[Python 调用](https://docs.python.org/3/reference/expressions.html#calls) 与[字典显示](https://docs.python.org/3/reference/expressions.html#dictionary-displays)分两个阶段处理。字面量映射内部同名键取最后一次。进入调用的两个显式 keyword 重名记录为 `syntax`，跨展开重名记录为 `expansion`，其余为 `binding`。显式 keyword 按[标识符规范](https://docs.python.org/3/reference/lexical_analysis.html#names-identifiers-and-keywords)做 NFKC 归一，字典字符串保留原值。仅取唯一 `**` 形参的普通函数，不把具名形参或位置参数混入收集器。

[ECMAScript 对象初始化](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-object-initializer)的普通数据属性同层重写后值有效。显式对象展开先完成内部写入，再向外层贡献每个键一次。只考虑平常的字符串、自身数据属性和可确证的十进制整数键。访问器、动态键、开放展开、特殊原型设置和未知脚本作用域退让。JS、TS、TSX 共享这一书面层面的模型，`stage=object`。不做 [TypeScript 类型兼容性](https://www.typescriptlang.org/docs/handbook/2/objects.html)或编译接受性判断。暂未纳入 ArkTS 和 SQL。

## 契约和证据

选择完整调用表达式，向 `Inspector.assess(..., fact="named_inputs", contract=...)` 提供以下五个字段。

* `target` 和 `parameter` 为同文件声明名、形参名的精确 UTF-8 半开区间，均为 `{start,end}`。
* `keys` 为 0 至 32 条有序的 `{name,required}`，名称唯一，至多 128 个 UTF-8 字节，允许空字符串，排除 NUL。名称是比较值，无额外归一。
* `closed` 为真时未列出键记作不支持。为假时仅要求已列出的必填键。
* `unique` 为真时外层同名的额外出现违反契约。设为假仍保留原始重名证据。

模块调用为 `describe(flow,file,node,unit,contract=NamedInputContract(file,node,target,parameter,keys,closed,unique))`，其中四个位置中的三个节点均来自同一快照，`keys` 是二元组构成的元组。无契约时未决。完整响应含调用、声明与形参位置。按键来源的字节顺序列出 `entries`，每项有索引、契约索引或 null、键和值位置。顺序用于引用证据，不代表运行时枚举顺序。`collapsed` 是投递到外层前已被内部覆盖的键位置。`duplicates` 是最外层重复组的条目下标。`effective` 是最终有效条目下标集合，Python 的语法或展开冲突令该字段为 null。书面约定的 `comparison` 另列 `missing` 契约下标、`unsupported` 条目下标和受限的 `duplicates`，任一不空为 `violated`，其余为 `satisfied`。即便书面约定允许重复，Python 的冲突仍会阻止投递。结果不声称运行、绑定或编译成功，不包含键名或值原文。

## 输入与评分

固定清单 SHA-256 为 `4e04b6be18a0930ac531b4237a3b61b6edb9861bb3c184901a1c6e20d43fb380`，按键排序、紧凑 ASCII JSON 对 rows 计算。样例是自写绘图和尺寸文本。逐例手写进入外层的名称、阶段和内部覆盖位置，再用纯集合运算生成书面比较。键证据由文本标记独立定位。字符串从不编译、执行或导入。

|语法|满足|违反|应未决|合计|
|---|---:|---:|---:|---:|
|Python|10|11|15|36|
|JavaScript|11|13|20|44|
|TypeScript|11|13|20|44|
|TSX|11|13|20|44|
|合计|43|50|75|168|

三种对象语法共用 44 个模板，不将三次呈现视作三个独立语义家族。违反中分别有 18 个缺失、23 个重复、20 个未支持，可重叠。每个位置同时要求契约、阶段、有效源、内部覆盖、键位置、值位置落在调用内和索引对应。无法对齐、拒答、过强和残留证据分别计数，不合并为命中。

旧版 `call_binding` 仅对 Python 可判组核对阶段、被覆盖计数和展开后的键位置。`argument_slots` 仅核对对象语法是否有位置答案。对新协议保护组有旧答案时标为 other-scope。两者均没有外部键约定。词法 `binding` 和 Java 的 `record_comparison` 没有可比键。旧引擎摘要为 `f4c55f744bb40656fd6e886ff854e8114518b01a63727bf8a10fbc10b3bf6f38`。

设单文件、至多 128 KiB、4096 个树节点、每调用至多 512 个树节点、64 项输入、6 层对象展开。保护组包含错误锚、遮蔽、未知表达式、开放展开、过大输入和特殊属性。每个位置新建 Inspector 后立即重查，正反序各一次。冷计时包含构建与首次查询，重复计时只含再次查询。按最近秩报告 p50 和 p95。每个模式保留首次响应，重查不增加分母。反序按原编号还原后比较答案摘要。命令拒绝覆盖已有输出。

```sh
python -B -m evaluation.quality.named_inputs freeze --out inventory.json
python -B -m evaluation.quality.named_inputs baseline --out old.json
python -B -m evaluation.quality.named_inputs module --out first.json
python -B -m evaluation.quality.named_inputs module --reverse --out reverse.json
python -B -m evaluation.quality.named_inputs public --out public.json
```

基线命令仅在保存的旧引擎副本内运行。公开模式待入口接入后执行。
## 首轮复核

首轮在 Linux 单核的隔离副本完成，先固定清单和旧响应，随后只增加独立模块。以下数字均含 75 个保护位置。

|模式|冷 p50 / p95（微秒）|重查 p50 / p95（微秒）|冷总量 / 重查总量（毫秒）|
|---|---:|---:|---:|
|既有查询|227 / 736|14 / 23|97.06 / 2.62|
|独立模块|228 / 845|23 / 35|100.71 / 4.68|

两者走不同接口，计时反映这批小型输入的观察成本。冷查询的单次样本包含首次模块加载，不能从这组数字推导通用加速比。

旧查询在 21 个可判 Python 位置均给出相同的阶段、键位置和内部覆盖数。在 72 个可判对象位置均未决。其余 75 个保护位置中，4 个 Python 和 2 个 JS 有范围不同的旧答案，69 个未决。旧版没有外部键比较，以上 6 个答案也不据此判错。

新增查询得到 43 个满足、50 个违反，93 个可判位置的键、来源与比较均符合手工登记，75 个保护项均未决。无过强、漏答、未对齐或异常。仅验证书面形态和显式约定，例如允许重名的 Python 书面约定可能满足，同时投递仍因语法或展开冲突被阻止。

* 旧响应摘要为 `c0428e2dde2a609a24e213a592f4ab693f7d3f045646558bb8d358ae781111e0`。
* 首轮模块引擎摘要为 `cd6c075c02d229ef71c3b2ed46d12fdf664e8140a83deb0b8239af71380f19b8`，响应摘要为 `89c20d088405cd20bc790f2358747aca98659c7c333b36cad361a6a574339a0c`。
* 两种模式的逆序和同快照重查均与原答案相同。响应摘要不含计时，清单、生成与评分脚本、预登记、旧响应、首轮实现及响应分别留存。

运行 `python -B -m unittest discover -s tests -p test_named_inputs.py` 复核独立模块。模块测试使用 Inspector 的内部 flow 和 unit 接口绑定节点。另查私有缓存最多 32 处，键为文件、调用和形参节点。缓存仅保存快照内的来源证据和固定诊断。切换契约每次单独比较，输出不共享可变列表。测试另含改动后同偏移旧锚、签名切换、超限保护、空键与多字节名称。补充测试不改变冻结分母。
