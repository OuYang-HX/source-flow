# 0.35 · 改动后复用语法树，调用时保留对象与参数的关系

问两个独立问题。改动后重查同一段源码，多久能给出同一答案？多个变量在同一路径上一起改变时，能否在返回值中保留这种关系？[计划](update_plan.md)与[候选源码](https://github.com/OuYang-HX/source-flow/commit/90858918936123f63be74654d6bdcf2deef1bea1)在读取两组新题前冻结。原始实验在本地按摘要登记，公开提交的时间较晚。以下均为合成绘画教学源码的静态观察。未编译、执行或导入被查文件。

## 从一个调用开始

红笔的整数参数是 4，方法加 2。蓝笔的参数是 9，方法减 3。原先两个分支都返回 6。如果把蓝笔的参数改成 8，整段函数可能返回 5 或 6。查询一直选择同一个调用的 UTF-8 半开字节范围。

```python
from jstring import Inspector
file = "Palette.java"
source = b"""
class Brush { int size(int n) { return n; } }
class Red extends Brush { int size(int n) { return n+2; } }
class Blue extends Brush { int size(int n) { return n-3; } }
class Art { int paint(boolean warm) {
    Brush p = new Red(); int w = 4;
    if (!warm) { p = new Blue(); w = 9; }
    return p.size(w);
} }
"""
call = b"p.size(w)"
start = source.index(call)
before = Inspector({file: source}, incremental_syntax=True)
after = before.updated({file: source.replace(b"w = 9", b"w = 8")})
for view in (before, after, before):
    row = view.at(file, start, start + len(call), facts="correlated_constraints")
    print(row["facts"]["correlated_constraints"]["values"])
```

输出依次是 `[6]`、`[5, 6]`、`[6]`。旧快照仍有效。这个小例子不到 1 KiB，修改文件会完整重建。`updated` 需要传入下一版的完整文件映射，省略的文件按删除处理。

## 改动的代价

`Inspector`、`Evaluator` 和 `review` 接受 `incremental_syntax=True`。命令行 `review --incremental-syntax` 用同一策略。默认关闭。字节不变的文件原来就能复用。对同语法、原树无错误、两版均在 1 KiB 到 4 MiB 的文件，将改动归为一个 UTF-8 安全的连续区间。区间按两版较长的一侧计算，最多占较大文件的四分之一。只在树的副本上提交编辑。若结果出现语法错误，再整文件解析一次。改变的文件重新计算语义。`Evaluator.incremental_files` 和启用时的统计 `incrementalFiles` 给出走这条路径的文件数。

[冻结的编辑实验](syntax_comparison.md)每个环境有 286 项比较和 1,584 对计时。比较树的命名与匿名节点、位置、叶子、恢复状态、公开查询和保留的旧快照。三台机器与双重建对照之间，质量摘要、回答摘要和未完成数均无差异。每组 11 种语法各 12 个事实，132 个中有 36 个未完成，其中 33 个是有意给出的不完整选区。它们全部计时。

下表是先取每种语法 24 个配对比值的中位数，再跨语法取中位数。比值为默认重建耗时除以开启后耗时。大于 1 表示后者较快。以同一已查询的父快照为起点，计入更新和四个查询范围，排除初始建树、读盘、ast-grep 定位与结果序列化。宽改为同时修改文件头尾。大小为生成目标。

| 大小与修改 | Linux A | Linux B | Windows | 每台复用语法数 |
|---|---:|---:|---:|---:|
| 512 B 局部 | 0.988 | 0.991 | 0.975 | 0 |
| 512 B 宽改 | 0.992 | 0.993 | 0.984 | 0 |
| 6 KiB 局部 | 2.910 | 3.212 | 3.289 | 11 |
| 6 KiB 宽改 | 0.978 | 0.983 | 0.983 | 0 |
| 18 KiB 局部 | 5.883 | 6.122 | 5.845 | 11 |
| 18 KiB 宽改 | 0.986 | 0.993 | 0.999 | 0 |

仅在局部修改的两组大文件上观察到一致收益。Linux A 的双重建对照六组为 0.997 到 1.005。每个对照都保留完整采样。不同设备和不同输入的结果不相乘，不能据此推断整条 PR 流程的倍数。

## 分派与跨过程结果

`correlated_constraints` 继承 [0.33 接收者解析](joins.md)的分配点、别名和重载选择。按至多四个入口布尔参数的赋值划分调用方。对同一分区中的接收者和实参共同求解。额外允许只读形参的简单整数方法，包括返回、分支、条件表达式和受支持的算术与转换。沿用调用方工作预算，单个候选方法最多 256 个语法节点、16 KiB。拒绝通过该扩展推断写入、嵌套调用、字段读取或缺失返回。假定源码有效，讨论正常返回。任何不完整结论都需保留复核。

[分派协议](dispatch_groups.md)要求值集合和实现、返回、调用与接收者的精确位置同时正确，文件顺序反转、重复查询后答案仍然相同。

| 独立题组 | `receiver_constraints` | `correlated_constraints` |
|---|---:|---:|
| 76 个有限结果的稳定联合精确数 | 0 | 72 |
| 其中未决数 | 76 | 4 |
| 开放参数与残缺声明的未决数 | 8/8 | 8/8 |
| 无真值容量观察组给出有限断言 | 0/4 | 4/4 |

四个有限未决项涉及 sealed 形参。两种查询均无复问差异，有限组未发现排除真值的回答。容量观察组每题有五处分配，按入口布尔值分区可减少同一状态中并存的对象。这四个断言仍按原登记排除在正确数和错误数之外。

原始基准使用先前引擎。新引擎运行原查询可逐项重现全部 352 个旧回答。另在 Linux A 上用新引擎反转顺序配对 24 轮。每轮 88 个独立快照，分开计时。建快照的中位耗时为 11.88 与 13.41 ms，首次查询总计 155.51 与 193.25 ms，复问 1.77 与 2.92 ms。额外查询有成本，建议按选区启用。

## 其他回归

* 按 [Go 命名参数规则](https://go.dev/ref/spec#Function_types)校验整组名称、分隔符、换行、类型和重复声明。保留原始名字的字节范围。已见的 [Go 与 SQL 变体](boolean-variants/)从 118/130 到 130/130，修正 12 个 Go 未决，另外 118 个回答逐项一致。顺逆序一致。属于开发回归。独立首次 [423/453](logic.md) 的分母、错误和异常全部保留。
* [位置与评分对照](results/updates/direct35.json)涉及先前 322 份归档。已有判定和选区没有变动。没有增加 CWE 覆盖或全量漏洞识别的结论。
* `state` PR 路径在 Linux A 取 192 对，0.34 到 0.35 的中位数为 21.327 → 21.169 ms，P95 为 27.822 → 27.876 ms。混合 `state,constraints` 首次查询为 142.540 → 141.902 ms，P95 为 167.444 → 171.234 ms。`reachability` 为 128.132 → 128.335 ms，P95 为 150.482 → 152.197 ms。尾部耗时有所上升，原始样本可复查。没有作显著性或最坏情况保证。

## 复算

在此版仓库根执行 `python -B -m evaluation.quality.updates` 复算已有归档。附加 `--live` 重新跑分派、变体、编辑等价与重用追踪。`--capture 新目录` 用冻结引擎另存变体与分派计时。编辑计时按[原方案](syntax_comparison.md)单独采集，使用 `python -B -m evaluation.quality.update_costs evaluation/quality/results/updates` 复算。独立登记的校验清单保留原 `public/` 前缀，映射到本仓根目录。Windows 流归档时统一 LF。

[总校验记录](results/updates/verification35.json)列出引擎阶段、发布前的三平台结果和逐文件摘要。[逐组计数](results/updates/observations.json)含全部时序分组，质量摘要只能检查记录是否一致。重建实际观测需要复跑。
