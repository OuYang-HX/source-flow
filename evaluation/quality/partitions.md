# 0.23 分支相关性、事件顺序与余额

**使用建议**　PR 仍先选 `state` 或 `constraints`。同一个布尔输入决定多次写入时，可对少量 Java 位置额外查 `partition_state,partition_constraints`。整套 Java 语料上，分组与 0.22 可选的位宽分析交付了相同的告警列表，两台 Linux 上耗时增加。`--facts all` 和默认检视没有加入这些查询。

## 在一个位置保留条件之间的关系

```python
from jstring import Inspector

source = b"""class Art {
    static int width(boolean doubled) {
        int a = doubled ? 2 : 1;
        int b = doubled ? 4 : 2;
        return b - a - a;
    }
}"""
focus = b"b - a - a"
start = source.index(focus)
view = Inspector({"Art.java": source})
result = view.at("Art.java", start, start + len(focus),
                 facts="partition_state,partition_constraints")
print(result["facts"])
```

这个表达式在两种入口取值下都为 0。将 `a` 和 `b` 各自的值域任意组合，会把不能同时出现的值放到一起。新查询按形参的入口取值维护独立的有界工作队列，组内重新赋值和提前退出仍由原有控制流处理。实参按 Java 求值顺序访问。只在选中位置合并到达它的结果。这里借鉴了[轨迹划分](https://www.di.ens.fr/~rival/papers/esop05-partitioning.pdf)的做法，分组依据限制在声明明确的布尔形参上。

- 按读取次数优先选取至多 4 个形参，最多 16 组。方法超过 4,096 个语法节点时不分组。保留的分析族最多 32 个，语法节点数与分组数的乘积之和不超过 32,768。没有形参需要拆分时复用位宽分析。
- `partitionCount` 是实际使用的组数。预算不足时丢弃未完成的分组状态，尝试不分组的保守结果并标记 `partitionFallback`。`unresolvedCall` 说明证据中出现了未闭合的调用。`complete` 只说明所问事实有依据，可能只是整数类型允许的整个范围。
- 采用同一份不可变源码快照。默认模型摘要不含候选的实际整数值。摘要中的调用标记不表示可以从某一入口控制该值。

## 独立留出与已知退步

先登记[引擎、题目、评分与切分承诺](partitions_lock.json)，再打开留出组。[独立协议](partition_oracle.md)对两组各分配 42 个互不重叠的题族，每族 4 个选点。每组有 156 个数值问题和 12 个拒答对照。观察对象既有表达式，也有整个方法。正序、反序和同快照重询结果一致。开发和留出已公开，仅供回归。

| 组别与判据 | 0.22 整数存储 | 0.23 分组 |
|---|---:|---:|
| 开发组的值与区间同时精确 | 12 / 156 | 144 / 156 |
| 留出组的值与区间同时精确 | 24 / 156 | 144 / 156 |
| 留出组中区间精确 | 35 / 156 | 148 / 156 |
| 留出组联合判断过度断言 | 4 / 12 | 8 / 12 |
| 留出组单看值查询过度断言 | 0 / 12 | 0 / 12 |

[留出首答](results/partitions/holdout.json)与[基线](results/partitions/baseline-0.22/holdout.json)逐项对齐，原有 24 个精确结果全部保留，56 个宽结果和 64 个未知转为精确。仍有 8 个压力项与 4 个控制流和调用混合项未得到精确值。新增的 4 次过度断言来自无法解析调用时整型全域仍被当作完整区间。它没有排除真实整数，但不符合事先规定的拒答要求。保留[全部逐项评分](results/partitions/holdout-score.json)，未知和退步不折算为成功。

在同一台 Linux 的首次正序留出查询合计 101.28 → 151.90 毫秒，复查为 3.88 → 4.70 毫秒。这是难题集的耗时，不能代替日常增量检视成本。复用上一轮已公开的 73 个留出位置时，有限值精确从 51/61 到 61/61，区间精确从 55/65 到 65/65。第一次转接旧协议未正确转发命名参数，292 次均触发 `TypeError`。[原始故障](results/partitions/adapter-error-holdout.json)与[修正转发后的评分](results/partitions/storage-holdout-score.json)分开存档。另有 300 个实参先后顺序位置由未知转为精确，均为补充回归题。

## 显式事件契约与增量检视

`Inspector.assess` 或 `inspect --contract` 接收同一份源码中的字节区间。每个事件锚定一条完整语句，`phase` 选择 `before`、`after` 或 `exit`。调用者提供语句的外部含义。模型不根据函数名猜含义。

- [guarded_events](guarded_events.md) 使用 `events` 中每个位置的 `next` 转移行、`initial` 与 `allowed`。在受支持的语法中枚举布尔入口，避免组合互斥的分支。196 个问题中 163 个精确、33 个按约拒答。另保留 32 个历史对照。
- [event_balance](event_balance.md) 使用 `events` 中的 `delta` 和外部指定的 `initial`、`lower`、`upper`。分别看当前位置和此前所有步骤，保留一度越界后回到界内的见证。610 个问题中，原有转移表能回答 350 个，新查询能回答 500 个，110 个因选区、漂移或预算等原因拒答。
- [增量复算](review_dependencies.md)检查 603 项编辑。增量结果和重新解析结果 603 项一致，包含 96 个应保留的未决项、33 个额外复核及 30 个保守处理项。共复用 479 个位置。两种执行方式相同不代表每一项语义都已证明。
- 另一个扩展的交叉验证暴露了 Rust 带形参时 `guarded_events` 取不到语言类型表的异常。[修复提交](https://github.com/OuYang-HX/source-flow/commit/462b7e29c696d2df47c21a8aaa3b91a88325bfd1)在未支持的形参上拒答，加入正反回归。最初冻结的分组引擎与修复版分别在两台 Linux 和一台 Windows 上通过 1,875 和 1,878 项测试，零跳过。修复前后的 217 份历史证据按[固定规则](replay_compare.py)比较一致，只归一化登记过的引擎标识等元数据。

## 教学练习和外部计分分开

[12 组显式约定](ledger_examples.py)覆盖 179、180、181、455、667、764、765、826、832、909、911、1419。每组在十种语法都要有独立位置的正反证据。912 个选点来自 720 份不同文本，分为 420 个顺序、300 个余额、192 个带守卫的顺序选点。SQL 没有纳入这些函数级练习。[20 条 ast-grep 选择规则](results/partitions/positions.yml)取回 4,180/4,180 个要求的位置，其他 4,882 个命中未标注。它们既没有被计为误报，也没有被当作已验证的真阳性。

[累计表](results/partitions/overview.csv)按 957 个现行编号及 11 种语法记录，语法练习为 666 格，条件事实为 325 格，独立 Java 场景计分为 6 格，9,267 格尚无练习，263 格范围外。按编号去重后 79 个只有语法练习，70 个有条件事实练习，6 个有外部场景评分，802 个仍缺证据。每格只保留一个先前类别。未按父级或相近描述自动加分。显式声明的事件、阈值和初始状态不能证明真实系统的资源含义、入口和运行时行为。

## 成本和可复核记录

`state` PR 的 96 对交替测试，中位 20.435 → 20.423 毫秒，P95 为 26.061 → 24.914 毫秒。另有 48 对/场景的编辑基准，Java 全改 P95 从 22.810 到 25.728 毫秒，Python 单处修改从 15.568 到 17.239 毫秒。保留这两个上升。两颗核心各自复测后，合并每场景 432 对的 Java 全改 P95 为 25.311 → 25.258 毫秒，Python 单处修改为 17.314 → 16.797 毫秒。小样本的尾部上升没有在加测中重现，不能断言整体提速。

对 [NIST SARD #111](https://samate.nist.gov/SARD/test-suites/111)，28,881 例、46,177 个 Java 文件、590,494 个原始命中和原计分协议保持不变。这些文件只经源码解析。`guarded` 的 6 类场景共 47,669 个初始候选。默认方案送审 42,385 个，位宽和分组各送审 40,599 个，后两份逐例账本相同。包含 13,592 个正场景和 27,007 个负场景，直接逐点筛选仍丢 25 个正场景。按每个进程内的 `elapsed` 统计，默认到分组的总秒数如下。

| 主机 | 默认 | 分组 |
|---|---:|---:|
| Linux A | 403.645 | 421.517 |
| Linux B | 699.203 | 774.847 |
| Windows | 1,321.793 | 1,228.995 |

这组全量耗时每机每臂只跑了一次。两台 Linux 有上升，Windows 有下降。Windows 中仅 ast-grep 阶段就从 511.981 到 466.699 秒，且有其他核验并行，不能单独归因给分组。

[三机记录和完整文件摘要](results/partitions/verification23.json)包含[首次观测的还原信息](results/partitions/first.json)、[逐场景转换](results/partitions/partition-paired.json)和每批性能原始记录的校验值。语料回放使用登记时冻结的 Java 引擎。其提交树另有一项 Git 换行属性修订，分析代码字节未变。后续修复只涉及 Rust 形参类型验证。完整语料计时没有在 Rust 修复版上重复。

### 复算

```sh
python -B -m unittest tests.test_partition_release
python -B -m evaluation.quality.catalog 911 go
python -B -m evaluation.quality.partitions --out fresh-partitions
python -B -m evaluation.quality.partition_replay --juliet "$JULIET_JAVA_ZIP" --base fresh-default --out fresh-partition-java
```

`partitions` 需要和[位宽实验](storage.md)相同的语法库与 ast-grep 环境。最后一行需要先在同一引擎上按[原命令](../cwe/catalog.md)生成 `fresh-default`。所有输出应使用新目录。重放旧实验时用相应提交，更新版本产生的引擎摘要和时间记录将不同。
