# 分支相关的对象身份与状态

[原直线合约](typestate.md) · [预先登记](split_handles_plan.md) · [定位和评分](split_handles_study.py) · [时间和校验](results/split_handles/checks.json)

`handle_state` 的 `typestate` 模型可以加 `branches="zero-tests"`。每个数值形参只观察是否为零，按声明顺序列出所有组合，末位变化最快。比较运算只允许形参与字面量 0 的相等、不等或反向形式。每个分支携带能到达的输入行，同一形参再次出现时使用原分组。实际到达两个分支时才复制已有的对象绑定及历史前缀，所有路径复用同一套直线辅助函数摘要。不同路径之间的句柄序号没有对应关系。

```python
from jstring import Inspector, Request

src = b"""def issue(n): return n
def retire(n): pass
def prepare(n): pass
def color(n): pass
def paint(side):
    x = issue(1)
    y = issue(1)
    if side == 0:
        prepare(x)
    else:
        prepare(y)
    if side != 0:
        x = y
    color(x)
"""
start = src.rindex(b"color(x)")
opts = dict(model="typestate", acquire="issue", release="retire", use="color",
            branches="zero-tests", transitions={"prepare":[1, 1]}, allowed=2)
q = Request("pad.py", start, start+8, "handle_state", opts)
answer = Inspector({"pad.py": src}).decide(q).to_dict()
```

两条路径选中的对象不同，但两者均已准备好。结果的 `paths` 按首个输入行排序，逐条保存 `rows`、`tests` 和有序身份事件。`disallowed` 为空，`comparison` 为 `absent`。改成在两个分支都读取第一个对象，非零那一行就需复核。`review --match --facts handle_state --contract '…' --format context --queue handle-state` 检查分组是否无重叠且覆盖全部输入、各行的分支决定是否一致，并重放每条路径的对象历史。简报给出首个不符合要求的输入行及具体分支，完整证据保存在原始报告中。

限定同一文件的显式标记、稳定数值形参、正常返回和按值传递。只追到顶层的选中调用。分支内可改写已有可变绑定，不新增局部声明。分支要求显式块或 Python 缩进，辅助函数内沿用直线要求。最多 4 个形参、16 个输入组合、每条路径 16 个判断、嵌套 8 层，共享 8,192 个工作单位。总证据至多 768 个事件、1,536 个事件位置。任一可达分支不能解释时，整项保留。

## 0.145 结果

- 十种过程语法的 480 项全部命中。原直线模式在这批含条件的题上全部未知。新模式逐行核对 320 道常规题的 1,280 个状态，全部与手标一致。160 个保护项仍为未知。校准和留出各有 80 个需保留、80 个可暂缓、80 个保护项。各分区 TP / FP / FN / TN 从 80 / 80 / 0 / 0 变为 80 / 0 / 0 / 80。
- 通用调用规则共命中 2,100 处，另 1,620 个没有手标，全部保留。计入这些位置时队列从 2,100 减至 1,940，缩减 7.6%。仅标注位置的非空页从 352,080 到 293,940 字节，含空页为 352,080 到 345,940 字节。
- Linux 交替执行的一次批处理，公用定位 134.9 ms，逐题审查 348.4 → 391.6 ms，队列分页 35.2 → 42.2 ms。时间包含创建检视器。按 `python -m evaluation.quality.split_handles_study` 可离线复核。
- [四个题族](split_handles_plan.md)只在给定操作含义下成立。数值是占位符，多种语法复用了题意。没有核实实际登录、数据库或远程组件，也没有测量模型准确率。SQL 不在该过程模型内。
