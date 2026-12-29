# Java 课堂 API 维护契约

## 预登记

核对本地 CWE 5.1（2026-12-16）的 `cwec_v5.1.xml` 后，将三个定义分别限定为普通 Java 绘图、颜色和名称 API 的维护问题。原始归档 SHA-256 为 `e04ddb2205652ad60d85116333e20b88f136229b9207b34b6b43dcff15257a56`。全部输入自写，仅读语法树，不编译、导入或执行片段，不查询真实平台、工程或服务。

| 课堂问题 | 唯一判据 | 确定的正例 / 反例 | 未决对照 |
| --- | --- | ---: | ---: |
| 477，声明弃用 | 唯一方法声明自身的标准 `@Deprecated` | 6 / 6 | 7 |
| 1177，项目停用 | 明确完备的项目停用清单包含该声明 | 4 / 4 | 4 |
| 589，版本可用性 | 目标版本中至少一个明确记载缺少该 API | 5 / 4 | 10 |

[清单生成和评分](api_contracts.py)固定 50 份不同的源码与选区组合，每个选中调用只回答一个问题。声明、注解和调用位置均由手写文本换算为半开 UTF-8 字节区间。标签来自题面标记和明列的项目或版本约定。清单按 `json.dumps(cases(), sort_keys=True, separators=(",", ":"))` 编码为 UTF-8 后的 SHA-256 为 `af0fd859061e1f34fedd4ee395416489be14d365f29de61047a497c7a2440e4b`。

`describe(flow, file, node, unit, *, contract=None)` 选中完整 Java 方法调用。返回 `kind=java-api-contract`、`question`、`verdict`、`complete`、`reasons`、`line`、`byteOffset`、`evidence`。确定时 `declaration` 必须给出被调方法完整声明的文件、行和字节区间，证据中必须有调用和声明的位置。输出中不写源码或方法名。以下契约互斥。

* 无契约时只回答 `deprecation`。标准 [Deprecated 注解](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Deprecated.html)在该方法自身的修饰符上时为 `marked`，并给出注解位置。没有此标记为 `unmarked`，不保证 API 仍维护。类、形参、同名重载、注释与字符串不作为该声明的标记。名称遮蔽、标准注解身份不明时保留未知。
* `Declaration(file, node)` 以精确的当前方法声明节点定位，文件名或方法名相同不足以匹配。`Prohibition(blocked, complete=True)` 使用这些声明的元组，问题为 `prohibition`，结论为 `prohibited` 或 `not-prohibited`。只有调用方确认清单完备，才可依清单作判断。空的完备清单允许判断不在表内，重复条目和未确认完备的清单均为未知。标记弃用与项目停用互不推出。
* `Platform(targets, rows, complete=True)` 的 `targets` 是非空目标版本元组，`rows` 是 `(Declaration, 版本整数, 是否提供的布尔值)` 的元组。版本是课堂编号，不与真实产品版本对应。至少登记两个版本，每个登记 API 需要对登记版本逐一明示是否存在，目标必须属于这些版本。只针对目标集合输出升序 `targetVersions` 及 `missingVersions`，没有缺失为 `available`，有明确缺失为 `unavailable`。调用可能受分支、短路、提前退出、处理器、注解等保护时保留未知。只支持调用方方法体唯一语句中的直接返回或表达式调用，允许外层括号。不推断调用方法的外部进入条件。

两个清单的 `complete` 均默认假。所有确定结论以语言有效且快照给出相关声明为前提。仅支持可证明唯一、可访问、实参类型与形参精确相符的直接调用。超出此范围的隐式转换、可覆盖接收者、失效定位、缺表、冲突记录或分析超限均为 `complete=false`、`verdict=unknown`，并说明原因。未知不进入反例数。按问题分列正确、误判、漏答、未决对照、定位不符、无效和异常。不得因答案缺失、未解析或能力限制而缩减分母。

冻结基线只复用已有的直接调用解析，统计能定位多少声明。仅定位到声明不能回答上述任一问题。候选只收到源码、调用位置与对应契约。评分需要问题、结论、调用及声明坐标、相应证据吻合，正例标记位置与版本范围也须一致。各命令独占创建输出文件。

```sh
python -B -m evaluation.quality.api_contracts --mode inventory --out inventory.json
python -B -m evaluation.quality.api_contracts --mode baseline --out baseline.json
python -B -m evaluation.quality.api_contracts --mode candidate --out candidate.json
python -B -m unittest discover -s tests -p test_api_contracts.py
```

## 作用范围与复核

[实现](../../jstring/api_contracts.py)复用快照的 Java 符号表和有界调用解析，再检查可访问性、实参与形参的精确类型。支持顶层非泛型类中的方法，包括已证明不可覆盖的实例调用。即使只找到一个同名同参数个数的方法，也要核对每项类型。这里只采用 [Java 方法解析](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2)中的保守子集。需要隐式加宽、装箱、可变参数、继承或未解析依赖时可以拒答。

项目清单证据在实际声明位置附条目数和是否在表中。版本证据按目标版本分别给出可用性。一个版本没有记录不能推出该版本缺少 API，缺失必须由明确的假值给出。声明节点须来自快照对应的语法树，重新解析后即使字节位置相同也要重新定位。不同契约之间不复用结论。

每次查询限快照 128 个文件，单个文件名至多 1,024 个字符，Java 合计 32,768 个语法节点和 1 MiB。调用及声明所在方法各限 2,048 个语法节点，选中调用限 128 个节点、4 KiB、16 个参数。契约限 64 个方法，平台表限 32 个不同版本、256 行，版本号为 1 到 2,147,483,647 的整数。版本问题还限制直接接收者和简单实参，不分析调用方之外的版本调度。

Linux、Python 3.13.18。基线 45 项匹配预登记的声明位置，4 项未解析，1 项只有非精确参数类型的直接候选。首次候选及增加文件名长度保护后的重放逐条相同。29 个确定标签、声明及相关证据全部吻合，21 个未决对照保持未知，各问题分别为 12/7、8/4、9/10。没有确认错误、漏答、无效响应或异常。结果仅适用于登记的课堂输入。

同一规范 JSON 编码下，基线两轮 `rows` 摘要为 `9d0e4fe073c37e182e1c93201aaf9f5030a94a0d4b645ce8de2b5a5e31f277af`，候选两轮均为 `7e926c702d11ab1659fe44a7bddd95b08aa8433fbb5fd4a37d38124e3bec5677`。整轮含冷导入、快照构造和评分，基线 73.238 / 75.770 毫秒，候选 88.688 / 86.981 毫秒。[专项测试](../../tests/test_api_contracts.py)另查声明过期、契约隔离、条件保护、无效表项、可访问性、坐标和预算，8 组通过。
