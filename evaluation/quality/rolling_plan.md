# 连续三次编辑的 PR 比较

在项目根目录运行，指定尚不存在的目录。首条命令生成唯一的原始文件 `pairs.json` 并打印汇总。第二条离线重算汇总，不启动分析引擎。

```sh
python -c "from pathlib import Path; from evaluation.quality.rolling import session; print(session(Path('trial')))"
python -c "from pathlib import Path; from evaluation.quality.rolling import summary; print(summary(Path('trial')))"
```

固定生成 Python、Java、Go、TypeScript 各 64 个绘图课堂文件，每文件 36 个笔宽函数。每步将前 4 或前 96 个文件首函数的笔宽常量扩大十倍，连续三步，下次以本次结果为基线。每侧选取前四、末四个文件的首个常量作为显式整段命中，比较局部语法并开启上下文配对。每次预期四处改变、四处不变，逐项核对文件、状态、语法完整性及全体修改文件，拒绝解析错误和映射超限。每个快照的题签覆盖路径、内容、命中和选项，另列源字节数和修改数。每一步完整报告按排序键紧凑 JSON 取 SHA-256，同一场景所有对应步骤必须一致。

固定随机种子 7603。每场景 6 对，独立抽取每对先跑哪一侧，再打乱两场景的对次。每侧从头开始，同一进程，不清系统缓存。普通侧三次独立调用 review。滚动侧一次 records_only 准备，三次 review，各自紧跟一次 updated，包括最后一次。用 perf_counter_ns 单独计量各次调用及更新赋值，排除题目生成、导入、报告核对、落盘和最终对象清理。没有额外预热或样本筛选。

按平台和场景分别阅读 medianNs。总时间先逐侧逐对求和再取中位数，各步骤中位数不能直接相加。medianRollingOverCold 为每对滚动总时间除以普通总时间后的中位数，低于 1 表示滚动较快。保留全部原始纳秒读数、顺序及摘要。离线只核验题签、顺序、分项和摘要一致性，不能独立证明原始计时真实。时间无通过门槛，小样本结果仅适用于这组连续编辑及显式命中。
