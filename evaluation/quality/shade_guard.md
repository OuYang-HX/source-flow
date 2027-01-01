# 哪些整数输入能把超出指定区间的值传到调用点

`guarded_range` 从选定的完整调用倒查整数参数的局部定义、分支条件和提前返回。给出整数输入的上下界、允许的实参上下界，以及从零起算的实参序号。所有区间都包含两个端点。

```python
from jstring import Inspector, Request

src = b"""class Palette {
    static void paint(int shade) {
        if (shade > 7) return;
        emit(shade);
    }
}"""
term = b"emit(shade)"
a = src.index(term)
policy = dict(selection="argument", argument=0,
              minParameter=-12, maxParameter=15, minAllowed=0, maxAllowed=7)
request = Request("Palette.java",a,a+len(term),"guarded_range",policy)
f = Inspector({"Palette.java":src}).decide(request).answer["facts"]["guarded_range"]
print(f["reached"],f["below"],f["above"])  # 20 12 0
```

色号大于 7 就返回，仍有 12 个负值到达调用。如果改为 `if (shade < 0 || shade > 7) return;`，只有 8 个输入能到达且都在范围内。给现有 [review 计划](review_questions.md)加上这个问题时，指定 whole match，对应如下。

```json
{
  "shade": {
    "match": true,
    "fact": "guarded_range",
    "contract": {
      "selection": "argument", "argument": 0,
      "minParameter": -12, "maxParameter": 15, "minAllowed": 0, "maxAllowed": 7
    },
    "queue": "guarded-range"
  }
}
```

SQL 选择整个 `WHERE` 子句，将 `selection` 改为 `where`，去掉 `argument`，加上 `"column": "shade"`。复用 [单整数键分区](../../jstring/sql_key_ranges.py)。假定是非空 int4 列，计数是可能放行的键值个数。实际表行数与键值分布需要另行确定。

## 计算方式

每个局部值用输入的线性表达式表示。比较的真假只会在根附近变化。按整数分界切分输入，每个分支保留各自的取值关系。短路右侧只在确实需要时求值。`pieces` 中的 `[lo, hi, m, n]` 表示该输入段的结果是 `m*x + n`。相邻且表达式相同的段合并，保留中间空洞。`reached`、`below`、`above` 按输入计数。`minimum` 与 `maximum` 指实际观察到的实参极值。不同输入可能给出相同结果。

适用于普通无返回值过程中的单个整数形参、局部复制、加减、常量倍乘、比较、短路条件、普通 if / else 和提前返回。假设动态语言的值确为整数且中间量均在有符号 32 位范围内。未到达选点、可能溢出、非线性乘积、未知调用或无法证明的副作用均保留未知。最多 32 个局部槽、256 个区间和 16,384 个求解步骤。

## 独立验证

[先登记](shade_guard_plan.md) 20 个手标结构再生成 11 种语法，共 220 个实例。每个划分 88 个可判、22 个未知。Linux 和 Windows 的评分一致。88 个越过下界和 88 个符合范围的实例全部达到预登记标准。44 个未知、40 个无标签位置和全部越过下界的位置保留复核。候选 260 个，保留 172 个。这里仅为 [CWE-839](https://cwe.mitre.org/data/definitions/839.html) 增补 10 格条件事实，已有 Java 证据不重复计数。[规则](results/shade_guard/positions.yml) · [校验](results/shade_guard/checks.json) · [分语法结果](results/shade_guard/layer.json)
