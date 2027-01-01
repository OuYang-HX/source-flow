# 按改动范围运行测试

在已安装依赖的 Linux 工作树根目录，把同一批改动涉及的模块合并运行。选择范围由开发者指定，入口不推断 Git 依赖。失败时先单独复验相关类或方法，修复后再跑受影响的模块。

```sh
python -m evaluation.check tests.test_named_callers tests.test_rolling_base
python -m evaluation.check tests.test_rolling_base.RollingBaseTests.test_history
python -m evaluation.check tests.test_named_callers.NamedCallers --log /tmp/source-flow-check.log
```

一行 JSON 汇总运行数、失败、错误、跳过、意外成功、总秒数和累计用例耗时最长的五个模块。模块计时不含发现和模块级准备时间，不设性能阈值。失败时最多附五条用例 ID 和异常末尾。失败、意外成功、加载异常或空选择均返回非零。异常文字可能含本地信息，分享前请检查。可选的 `--log` 只新建文件，保留打印和详细回溯，请留在本机。

里程碑可用 `python -m evaluation.check --all` 全量检查，CI 沿用原有全量流程。需要原始输出时用 `python -m unittest discover -s tests` 或 `python -m unittest tests.test_named_callers`。长耗时基准按[性能说明](../evaluation/performance.md)独立运行。

## 已归档实验的输入

变更涉及历史实验脚本或材料时，可以先把当前改动的仓根相对路径传入 `python -m evaluation.pinned_paths`。它只核对与 `evaluation/quality/results/*/verification.json` 中 `experiments` 相交的文件。不会重放语料或加载目标代码。路径使用正斜线，`--all` 核对这些收据列出的全部实验材料，不覆盖其他来源的冻结清单。

```sh
python -m evaluation.pinned_paths evaluation/quality/gaps.py evaluation/quality/layers.py
```

若有摘要不符，先查首条记录列出的收据。需要保留历史口径时，用独立模块叠加新结果。不要靠重写原始校验值消除差异。
