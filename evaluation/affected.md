## 按改动选测

在仓库根目录传入一个或多个相对路径。直接按改动运行测试，或只查看建议的依据。没有匹配项时 `--changed` 会退出，只有显式传入 `--all` 才做全量发现。

```sh
python -m evaluation.check --changed jstring/arity.py
python -m evaluation.affected jstring/arity.py --explain
```

默认按名称排序输出一行测试模块，`--explain` 输出模块到依据列表的 JSON 映射。退出码 0 表示有建议，1 表示无匹配，2 表示输入或解析错误。

只接受 tests、jstring、evaluation 及 evaluation 下 quality、cwe、paired 各目录直属的 Python 文件路径，允许已删除的文件。静态读取 tests 和 evaluation/quality 的直属 Python 源码，依据改动测试、同名、直接导入、下划线转连字符后的事实名字面量和同名评测的一层反向导入推荐。字面量可能偶然同名，动态引用或更深依赖可能遗漏。建议仅供局部验证，不能证明其余测试不受影响。

## 合并复查已经定位的题组

当改动没有触及输入、规则和评分时，选择受影响的 [Site Trial](quality/site_trial.py) 一起复查。

```sh
python -m evaluation.quality.recheck_site --brief \
  pen_tail_study pen_sql_study panel_base_study panel_hook_study \
  paint_object_study pencil_exit_study
```

修改 `review_context` 或送审条件时，把受影响事实最近的冻结题组放进同一批。即使结论不变，增加展示字段也可能改变上下文字节数。可以在 `evaluation/quality/*_study.py` 查找事实名及选项。只在新选项下提供新的展示字段，避免改写已经验收的旧答复。

省略 `--brief` 可查看每组摘要。唯一一组时沿用原输出格式。只复用已验证的命中位置。仍然从源码求解全部指定位置、生成队列、按原分母计分并检查证据。原始数据相同时，新结果的验算同时核对基线。发生变化时独立回放原包，列出前五个变化项并以非零退出。输入、选择器、注册脚本或证据校验失败时拒绝复用。新增定位和需要核对平台差异时，使用各题组的 `--capture` 写入新目录。

在同一进程预加载以上六组后，交替运行逐组、合并、合并、逐组。使用同一引擎与注册数据。696 项的完整原始结果摘要、评分和各项变化均一致。

| 平台 | 原逐组两次，毫秒 | 合并两次，毫秒 | 均值降幅 |
| --- | --- | --- | --- |
| Linux | 1380.55, 1179.54 | 771.14, 789.60 | 39% |
| Windows | 3653.03, 3357.27 | 1774.96, 1739.07 | 50% |

这些数值只描述开发中的复查过程，不含 ast-grep 定位、远程传输或新进程启动。完整仓库测试由阶段提交的双平台 CI 执行。


## 阶段提交时核对全套

`python -B -m evaluation.parallel_check --jobs 3` 运行与 `unittest discover -s tests` 相同的测试目录。开发时仍按受影响路径验证。阶段提交使用完整套件。`--jobs` 可选 1 到 4，用 1 可在单个解释器内复查。若要查看串行逐项日志，可继续使用 `python -B -m unittest discover -s tests -v`。

- 以模块为单位分组，按用例数从多到少依次放入当前总数最少的组。保持模块内的顺序和类、模块级初始化。组间没有共享的模块状态。需要依赖运行次序的测试必须先消除依赖。
- 父进程执行一组，其余组由全新的 Python 进程执行。每个进程使用标准发现机制，核对完整 ID 清单的摘要。父进程按组核对实际开始的测试 ID 和顺序，不能仅靠总数相等通过。拒绝空清单、重复 ID、非标准测试套件及缺失的分组。
- 逐项跳过仍计数，整类初始化失败或未开始的测试不会当作通过。每个分组保留 unittest 的错误、失败、意外成功及子测试报告。正常时只打印每组与总计，分组耗时仅含运行，总耗时含发现与进程开销。工作流内独立的两套标注样例验证仍然执行。

相邻两个阶段的 GitHub Actions 测试步骤记录如下。使用[串行发现](https://github.com/OuYang-HX/source-flow/actions/runs/53187333397)时，5,715 项在 Linux 用时 314.357 秒，Windows 用时 402.922 秒。启用[三组并行](https://github.com/OuYang-HX/source-flow/actions/runs/53188147813)后，5,726 项分别用时 139.954 秒、254.624 秒。两次在每个平台均跳过 30 项。两个版本及托管机器存在差异，不能据此给出同版本加速比。通过时只需查看分组和合计行，出错再读具体失败记录。
