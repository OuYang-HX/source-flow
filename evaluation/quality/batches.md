# 0.31 批量接入与计时

如果一个任务只启动一次，可以把匹配合并提交给 CLI。已有 Python 请求处理进程时，建议每个源码版本建一个 `Inspector`。同一版的多条匹配可以共享语法树、直接调用索引和按需求解的结果。两次请求内容不同，就创建新的快照。两个版本要判断影响范围时，仍需使用 [review](../review.md)。

## 在进程内接收 ast-grep

在仓库根目录使用[随附的四条记录](../../examples/dataflow)。示例只读源码和扫描输出。

```python
from pathlib import Path
from jstring import Inspector

folder = Path("examples/dataflow")
files = {f"examples/dataflow/{name}.java": (folder / f"{name}.java").read_bytes()
         for name in ("Panel", "Layout")}
view = Inspector(files)
with (folder / "matches.ndjson").open(encoding="utf-8") as stream:
    rows = list(view.annotate(stream, captures="WIDTH", facts="state,constraints"))
print([r["analysis"]["facts"]["state"].get("value") for r in rows])
print(rows[-1]["analysis"]["facts"]["constraints"]["interval"])
```

前三个位置分别得到 4、7、3。最后一个位置没有唯一值，区间下界为 3，上界为 10。

- `records` 接收字典迭代器或文本流。大批量优先选择 NDJSON。例中为了展示结果收集成列表，实际接入可以逐条消费。
- `captures` 可省略以选中整条匹配，也可以按 `ruleId` 指定不同捕获名，例如 `{"ui-width": "WIDTH"}`。
- 只在已提供的文件内检索，检查语言、原匹配文本、捕获文本和 UTF-8 字节边界。一次最多分组 32 条，批内按文件查询，返回顺序不变。原记录的嵌套元数据按只读共享处理。
- 无法定位或验证记录时保留错误。无效的流格式或与已有 `analysis` 字段冲突会终止处理。检视端要保留错误、未完成和未知，不可把缺少结论当成可以过滤。
- 该接口只注释已经到达的记录。调用者需要提供跨文件依赖和可能受影响的未改动调用点。分析过程不会构建目标程序。

## 端到端成本

使用 [0.31 引擎源码](https://github.com/OuYang-HX/source-flow/commit/65240b2e212d77c3a35e671188bfc774f4f8991c)，在同一机器、同一版本下交错测量两种集成方式。每轮都新启动单线程 ast-grep 0.51.4，用同一条绘图规则扫描，再从磁盘读入显式 Java 文件，解析、计算 `state,constraints` 并序列化全部记录。CLI 另起 Python，进程内接口仅复用 Python 环境，重新构造快照。最后一列单独测同一快照再次消费原始 NDJSON 和输出，跳过扫描与重新解析。

每档另有一次预热。24 轮按三种规模的全部排列和两种运行次序轮换。表中均为毫秒，中位数 / P95（第 23 个有序样本）。逐条核对每轮答案、未决项和原始记录。Python 分别为 3.13.18、3.13.5、3.13.5。

| 环境 | 文件 / 命中 | 每批新启动 | 进程内新快照 | 同快照重读 |
|---|---:|---:|---:|---:|
| Linux A | 2 / 4 | 126.908 / 139.804 | 6.922 / 7.545 | 0.252 / 0.289 |
| Linux B | 2 / 4 | 197.353 / 207.941 | 11.031 / 12.247 | 0.468 / 0.608 |
| Windows | 2 / 4 | 537.930 / 707.442 | 24.594 / 26.618 | 0.448 / 0.718 |
| Linux A | 20 / 40 | 154.615 / 178.657 | 31.085 / 36.946 | 2.216 / 2.773 |
| Linux B | 20 / 40 | 251.701 / 273.535 | 59.437 / 74.794 | 4.425 / 5.100 |
| Windows | 20 / 40 | 587.748 / 757.640 | 71.040 / 80.723 | 3.644 / 5.156 |
| Linux A | 100 / 200 | 278.313 / 295.464 | 139.996 / 163.499 | 12.165 / 15.802 |
| Linux B | 100 / 200 | 486.254 / 501.512 | 265.556 / 289.736 | 22.481 / 28.362 |
| Windows | 100 / 200 | 810.565 / 1074.710 | 274.091 / 366.600 | 18.584 / 28.400 |

规模通过复制一对独立文件并修改包名得到，源码共 1,047、10,470、52,350 字节。大文件、复杂循环、密集跨文件依赖和宽分支会改变成本。目标目录由测试创建，没有用户项目代码。Python 从源码加载且未生成字节码缓存，操作系统文件缓存保留。计时不含版本获取、Git 差异、网络、模型推理和校验答案。不同机器的差异同时受到硬件及软件环境影响。以上时间只适用于本工作负载。

另在 Linux B 测量 [0.30 的 11 种语法](results/batches/polyglot-table.md)，总共 1,392 字节和 14 个 `TITLE`。该组测的是原有值查询，包括 10 个常量、2 个有限值和 2 个未知。24 轮合批管道中位数为 160.003 毫秒，逐文件启动的合计中位数为 1,394.862 毫秒。各组只有一两个位置，不能据此比较语言速度。见[协议与限制](polyglot_cost.md)。

## 引擎前后对比

只比较引擎版本时，保持 API、数据量和答案不变。Linux A 使用八组平衡顺序，每版 192 条内存计时，单位同上。

| 场景 | 0.30 | 0.31 |
|---|---:|---:|
| 单个 Python 文件 100 个函数，变动 1 个，`review` | 21.385 / 25.594 | 21.419 / 26.049 |
| Java、TS、Python 共 150 文件 300 个位置，`state,constraints` 首查 | 143.510 / 164.507 | 143.350 / 164.173 |
| 同快照重复 | 6.985 / 9.612 | 7.045 / 9.650 |
| 同位置 `reachability` 首查 | 130.102 / 150.836 | 130.501 / 150.437 |

对大型 `object_relations` 结果，每个快照另保留最多 4 项、合计最多 64 KiB 的序列化字节，读取时解码得到独立答案。16 轮交错测量 58 个快照，40 个完整，18 个未决，另 2 个在原协议中排除。首次 P95 从 6.068 增到 6.092 毫秒，重复读取 P95 从 1.104 降到 0.164 毫秒。单次独立跟踪时，58 个快照合计存活的 Python 分配从 5,968,111 增到 6,049,447 字节。该值和进程总内存口径不同。

## 判断能力与边界

新增 [字段映射](mapping_exercises.md) 的教师契约。Python、JavaScript、TypeScript、TSX 上共 139 个不同的函数锚点，159 个问题。一个函数可有不同的字段对应关系。只在给定整数范围和简单记录的前提下判断。这些样例没有业务语义标签。

- 80 个同形的值级问题，36 个违反给定关系、44 个符合。四种语法合计逐点核对 2,616 个输入。
- 16 个结构差异单列，63 个范围外问题全部保留未知。初始类型化接口、公用接口、逆序及重复结果均保留在[记录目录](results/batches)。
- 增加 1474 的四个条件性事实单元。累计 957 个现行编号中 6 个有独立语料评分，102 个有条件事实，79 个只有语法例对，770 个尚未获得上述证据。每个编号只计最高一级。程序分析类事实不表示可以据此诊断漏洞。
- 对照 0.30，之前的 319 个证据文件在既定归一化方式下无结论或位置变化。未再运行全量 Java 送审队列，不把新能力折算成误报减少。

## 复现

在安装项目依赖并准备指定 ast-grep 的环境中，用未占用的输出目录。首条离线测试读取归档，校验文件摘要并重算分项成绩与分布。其他命令重新计时或求解，结果会随环境变化。

```sh
python -B -m unittest discover -s tests -p test_batch_release.py
python -B -m evaluation.quality.pipeline_live --out out/pipeline
python -B -m evaluation.quality.mapping_exercises run out/fields
python -B -m evaluation.quality.mapping_exercises verify out/fields
python -B -m evaluation.quality.catalog 1474 python
```

[验证记录](results/batches/verification31.json)锁定三台执行机上的源树、2,543 项引擎测试、工具版本、计时样本和结果文件。另有 [0.30 计时](results/batches/cli.json.gz)、[0.31 成对样本](results/batches/paired.json.gz)、[跨版本对照](results/batches/equivalent31.json)和[逐单元清单](results/batches/overview.csv)。
