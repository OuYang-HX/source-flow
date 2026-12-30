# Java 617 教学场景预登记

[登记表](results/lesson_groups/registration.json)覆盖 SARD #111 Juliet Java 1.3 清单的 617 组。按清单从 1 起编号，21970–22003 共 34 个单文件用例。清单外驱动不属于分母。生成器先核对完整 ZIP 的 SHA-256 和原清单统计，再仅对目标文件提取类中方法声明与边界。无引擎输入、预测或候选筛选。

沿用 [scenarios.py](../cwe/scenarios.py) 的入口和变体分组，将教学模板口径扩展到 617，单独报告。每个场景恰有一个方法，以清单编号和入口名定位。字节区间从 0 起，右端不含，行号从 1 起，两端均含。每个用例唯一的清单标注行都在 bad 内，仅用于一致性检查。负标签来自具体编号入口的教学约定。缺少标注行本身不能证明安全。

| 模板 | 变体 | 正例 bad | 负例 good1 | 负例 good2 | 未标记 |
|---|---|---:|---:|---:|---:|
| false | 01–17 | 17 | 17 | 13 | 36 |
| length | 01–17 | 17 | 17 | 13 | 36 |
| 合计 | 34 个用例 | 34 | 34 | 26 | 72 |

01、12、16、17 每种变体跨模板有 2 正 2 负，其余各有 2 正 4 负。166 个方法中 94 个参与教学评分。后续按 [scoring.py](../cwe/scoring.py) 对每个场景每个视图计一次，至少一次命中为入队，零命中也保留。缺失的测量需要另报，不能当作零命中。

34 个 good、34 个 main 和 08 变体的 4 个私有辅助声明保留 null。签名不足以证明委托、调用关系或辅助方法应归入哪个场景。没有多成员场景或入口冲突。登记不判断语句、运行时可达性、实际漏洞或具体检测规则适用性，也不并入原六类成绩。

在项目根目录设置 JULIET_JAVA_ZIP 指向固定归档，运行以下命令即可复核。

```sh
python -B -m evaluation.quality.lesson_groups | diff - evaluation/quality/results/lesson_groups/registration.json
python -B -m unittest discover -s tests -p test_lesson_groups.py
```
