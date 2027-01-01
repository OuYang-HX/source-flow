# 0.88 · 批内复用分支结果和句柄前缀

[固定计划](observation_batch_plan.md) · [实际负载](observation_batch_cost.py) · [原始样本](results/observation_batch/)

`Inspector.decide_many` 保持请求顺序。对相同源码位置的 `text_shape` 查询，复用一次相关布尔分支求值，再按指定符号、计数位置和阈值分别判断。不同选区、批次和 Inspector 不共享内容。最多保留四个选区，每个至多 8192 个文本码点，参数和证据仍按请求分开返回。

在 `handle_state` 中，同一文件、函数和三种角色相同的查询，可复用到达使用点的有序事件前缀。重新提问较早的位置时读取当时的身份、状态与证据长度，不会看到后续释放。最多保留四个分析进度。推进失败即放弃该进度，单条失败不影响后续请求。每个契约仍会单独校验，原有函数、事件和工作上限不变。

| 每组 144 个问题 | Linux 逐条 → 批量，ms | Windows 逐条 → 批量，ms |
|---|---:|---:|
| 24 个文本选区，各六问 | 26.83 → 8.12 | 70.40 → 22.77 |
| 8 个函数，各 18 处使用 | 50.61 → 10.19 | 104.26 → 27.70 |
| 144 个文件，各一问 | 31.71 → 30.48 | 74.00 → 69.76 |

第一次实验对分散文件也建立了复用计划，Linux 为 28.98 → 29.77 ms，Windows 为 54.83 → 65.06 ms。保留 [Linux 初测](results/observation_batch/initial-linux/checks.json)和 [Windows 初测](results/observation_batch/initial-windows/checks.json)。现只对同一选区多次提问、或同一文件有多次句柄查询时尝试复用。[Linux 复测](results/observation_batch/linux/checks.json)和 [Windows 复测](results/observation_batch/windows/checks.json)中三组所有原始决定逐项一致，跨版本与平台的完整结果摘要相同。

时间是每次独立预热后交替执行三对样本的中位数。Windows 分散组逐条的三次测量跨度为 49.39 到 76.09 ms，本组只能说明未观察到稳定的加速。未含视图初始化、定位和输出，不能外推为完整 PR 时延。
