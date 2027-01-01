# 0.76 按需倒查与连续 PR 的集中验证

先提交求解器、原始输入生成器、对照和评分方式。所有教学片段只解析。一台 Linux 重放冻结题集，另一台 Linux 和一台 Windows 比较两种设置的耗时。CI 在两个系统各做一次全量回归。针对同一证据不在三端重复收卷。把以下三项合在一次版本验证中，不为每项设置速度或得分门槛。

1. 以 ast-grep 0.51.4 重新采集 [0.75 的五组](operands.md)共 726 个问题，核对所有原始定位、答案与评分摘要。对四组实参题，复用其中较强的选项与原选区，添加 `callerIndex="by-name"` 后重复 396 问。核对正序、逆序、单独查询。沿用旧题签、计分和保护题，记录除索引说明与工作量外的全部差异，包括未知和拒答。全是历史回放，不计作新留出。
2. 在 [Java 调用组](name_plan.md)对比默认目录和按名查找。对照可解时逐项核对证据。对照超限时报告新旧耗时与求解状态，不算加速比。首查和复查均单列，同一次计时采样内使用相同源码视图。
3. 在 [四种语法的连续编辑](rolling_plan.md)上比较常规审查和滚动基线，核对包含映射和待审决定的整份输出摘要。两条路径都包含源码解析。滚动组还计入首次准备以及最后一次更新。

两项计时互相独立。进程启动、Git 读取、前端扫描和模型均不在计时区间。CLI 大批路径清单、预算和错误行为用集成测试验证。峰值分配仅用 Python 跟踪，原生语法树不在该数字承诺的范围。

```sh
python -m evaluation.quality.canopy_study capture --binary "$AST_GREP" --out "$CAPTURE"
python -m evaluation.quality.canopy_study names --out "$NAMES"
python -m evaluation.quality.canopy_study rolling --out "$ROLLING"
```
