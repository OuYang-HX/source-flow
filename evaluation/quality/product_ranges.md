# 输入相关的乘积如何保留端点

`argument_relation` 支持显式的 `model="multiaffine"`，契约中的矩阵沿用[联合不等式](inequalities.md)。当调用中存在两个不同输入的乘积，例如 `draw(x*y+x, x*(y+1))`，可以判断两个表达式在同一组输入下是否相等。

```python
from jstring import Inspector, Request

call = b"draw(x*y+x, x*(y+1))"
source = b"def paint(x,y):\n    "+call+b"\n"
a = source.index(call)
policy = dict(model="multiaffine", minParameter=1, maxParameter=4,
              forms=[[1,-1,0],[-1,1,0]])
q = Request("page.py",a,a+len(call),"argument_relation",policy)
f = Inspector({"page.py":source}).decide(q).answer["facts"]["argument_relation"]
assert f["numeric"]["margins"] == [0,0]
assert f["numeric"]["independent"] == [-18,-18]
```

## 成立条件

同一变量的各次读取共用一个符号。加减先合并同类项，乘法只允许两侧实际参与运算的变量集合没有交集。得到的多项式中每个变量最多一次。固定其余坐标后，当前坐标上的函数是仿射的，因此可以把极值移到该轴任一适当端点。依次处理各轴即可在顶点中取得全局最大和最小值。参看 [Reachability Analysis of Multi-affine Systems](https://calinbelta.com/wp-content/uploads/2023/12/reachability-analysis.pdf#page=7) 的矩形顶点表示。

独立的单变量项直接取端点。参与交叉项的变量最多 6 个，至多 64 个顶点。每个源表达式中间值都须落在 −32,767 到 32,767 之间，比较本身按数学整数计算。沿用 64 种调用组合、8,192 工作单位的上限。对相关因子的乘积、除法、多重到达定义、超预算和未知副作用给出未知。`x*x` 不可一般化为检查两端，在跨零的区间内其最小值可能出现在内部。默认仿射模式保持原行为。

## [原先登记](product_ranges_plan.md)的对照

48 道独立题，336 种源码文本，十种语法共 480 个位置。每道常规题用 16 组输入穷举核对手标和求解器。校准与留出各 160 个常规、80 个保护位置。两个分组的常规判断和端点均一致，160 个保护位置均保留。只给四个编号的 C 与 C++ 增加 8 格条件证据。

| 处理方式 | 常规未知 | 常规送审误报 | 常规漏报 | 全部 570 个位置仍待审 |
| --- | ---: | ---: | ---: | ---: |
| 原线性模式 | 320 | 160 | 0 | 570 |
| 仅用各实参独立上下界离线计算 | 0 | 150 | 0 | 560 |
| 新模式，保留实参相关性 | 0 | 0 | 0 | 410 |

90 个未标注命中全部保留。单轮 Linux 定位共 124 ms。求解、上下文及队列合计，原模式 413 ms，新模式 488 ms。原模式对这些乘法会提前停止。结论只涉及画板题中的数学关系。用 `python -m evaluation.quality.product_ranges_study` 可重新核对[保存的两组回答](results/product_ranges/checks.json)。
