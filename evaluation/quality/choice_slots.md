# 常量也可能由入口参数选择

原来的[入口依赖查询](entry_slots.md)沿赋值和实参传递查找显式数据。可选 `"conditions":"definitions"` 会追加选择不同赋值的条件，分别返回两类来源。默认成本保持原来的分析范围。

```python
def sketch(x, y, z):
    shade = 7
    if y > 0:
        if x < 0:
            shade = 9
    replyTile(x, shade, z)
```

选择完整的 `replyTile` 调用，使用 `--match --facts argument_dependency --queue argument-dependency --format context-pages`，约定如下。

```json
{"entry":"sketch","inputMask":1,"outputMask":2,"conditions":"definitions"}
```

| 字段 | 本例 | 含义 |
| --- | --- | --- |
| `valueDependencies` | `[0]` | 两处赋的都是常量 |
| `conditionDependencies` | `[3]` | 两层判断分别读取 `x` 和 `y` |
| `dependencies` | `[3]` | 两类来源的并集 |
| `comparison` | `present` | 选中的第一个输入出现在条件里 |

## 原理和局限

从选中的实参倒查。如果局部读取可由多处定义到达，就在该函数的有界控制流图中复用[后支配与控制依赖](../../jstring/dominance.py)，找到每条赋值对应的条件及外层条件。沿用同一张数据依赖图解析这些条件的操作数，允许直接调用的实参与返回映射。条件表达式则直接使用两个分支和条件。思路参考 [Ferrante、Ottenstein 和 Warren 的程序依赖图](https://doi.org/10.1145/24039.24041)。

只查询值的选择。它不会据此判断调用是否一定发生、两个输出是否一定不同、执行时间、权限或实际信息披露。两支都返回 9 的条件表达式也可能有语法依赖。可选模式不扩展到任意循环、异常路径、间接调用、隐式状态或跨调用点的可达性。条件求解不完整时保留未知。审查队列重新核对依赖图、位置与两类位图。

## 实验

[十种语法的教学样例](choice_slots_cases.md)固定第二个色号对外展示，第一项为内部输入。对 204 只登记该条件下的响应差异练习。独立手标每个输入取 ±1 的八行色号，核对哪些参数确实会改变该组样例的显示。引擎只提交结构依赖，不读取色号表。校准与留出各 60 题，均有 20 正、20 负、20 保护。两组全部 80 个常规答案的根位置及两类位图都正确。40 个保护项全部未知且送审，正例丢失 0，负例误留 0。150 个定位候选中目标 120 个全部命中，余下 30 个没有标签。Linux 单轮定位 67.7 ms，审查 152.9 ms，页面生成 4.5 ms，生成筛选页面 31.0 ms。

### 120 个文件的一次模拟 PR

每个文件的基线只有初值，变更加入冻结的条件赋值。成对提供调用记录，两种模式用相同命中位置和队列。预热后交替运行三轮。下表为中位毫秒，不含定位、进程启动或项目构建。

| 平台 | 显式数据审查 | 加条件审查 | 显式数据出页 | 加条件出页 |
| --- | ---: | ---: | ---: | ---: |
| [Linux](results/choice_slots/linux.json) | 103.2 | 129.7 | 1.8 | 3.2 |
| [Windows](results/choice_slots/windows.json) | 245.5 | 301.8 | 4.7 | 6.4 |

两个系统的页面摘要逐字节一致。待审 120 → 80，保留全部 40 个正例和 40 个未知。含分页信息的总大小从 93,108 降至 70,619 字节，减少约 24.2%。量的是 UTF-8 字节数，未测模型 token。仅代表这组变更。

* `python -m evaluation.quality.choice_slots_study` 从[已存回答](results/choice_slots/checks.json)离线核对分数。
* `python -m evaluation.quality.choice_slots_pr` 重新测量成对检视和页面生成。
