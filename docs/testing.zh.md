# 按改动范围运行测试

在已安装依赖的 Linux 工作树根目录，把同一批改动涉及的模块合并运行。选择范围由开发者指定，入口不推断 Git 依赖。失败时先单独复验相关类或方法，修复后再跑受影响的模块。

```sh
python -m evaluation.check tests.test_named_callers tests.test_rolling_base
python -m evaluation.check tests.test_rolling_base.RollingBaseTests.test_history
python -m evaluation.check tests.test_named_callers.NamedCallers --log /tmp/source-flow-check.log
```

一行 JSON 汇总运行数、失败、错误、跳过、意外成功、总秒数和累计用例耗时最长的五个模块。模块计时不含发现和模块级准备时间，不设性能阈值。失败时最多附五条用例 ID 和异常末尾。失败、意外成功、加载异常或空选择均返回非零。异常文字可能含本地信息，分享前请检查。可选的 `--log` 只新建文件，保留打印和详细回溯，请留在本机。

里程碑可用 `python -m evaluation.check --all` 全量检查，CI 沿用原有全量流程。需要原始输出时用 `python -m unittest discover -s tests` 或 `python -m unittest tests.test_named_callers`。长耗时基准按[性能说明](../evaluation/performance.md)独立运行。
