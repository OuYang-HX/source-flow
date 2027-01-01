# 0.95 · 从明确的 Java 分配追踪实例调用

`object_paths` 新增 `{"dispatch":"allocated"}`。选中一个可执行语句，得到执行后的局部引用、分配、字段写入和方法调用。代码只按提供的文件解析，不需要 classpath，也不编译或执行 Java。

```python
from jstring import Inspector, Request

files = {
    "Ink.java": "class Ink {}",
    "Tool.java": "interface Tool { Ink pick(Ink x); }",
    "Pen.java": "class Pen implements Tool { public Ink pick(Ink x){return x;} }",
    "Art.java": """class Art {
        static void paint(boolean day){
            Ink a = new Ink();
            Tool p = new Pen();
            Ink copy = p.pick(a);
        }
    }""",
}
stmt = "Ink copy = p.pick(a);"
pos = files["Art.java"].index(stmt)
q = Request("Art.java", pos, pos + len(stmt), "object_paths", {"dispatch": "allocated"})
data = Inspector(files).decide(q).to_dict()["answer"]["facts"]["object_paths"]
print(data["pairs"])
```

上例 `copy` 与 `a` 共享同一分配。按各布尔行分别追踪对象，不能从局部声明类型直接推断最终调用目标。先确认静态类型拥有对应签名，再沿实际分配类查找一致的实现。字段按其声明类给出位置。所有祖先字段先有缺省值，再按父类到子类的顺序初始化。同一初始化式在不同构造上下文中分配不同对象。

支持最多八层普通顶级类、每层至多四个仅有抽象方法的直接接口。构造限于空构造、单纯形参转发、简单字段赋值与受限初值。拒绝不明接收者、隐藏同名字段、递归、参与分派的同名重载、未解析类型、默认接口方法以及 `this(...)` 构造委派。仅在代码合法、单线程、正常到达观察点的前提下解释结论。规则依据 Java 语言规范的[初始化次序](https://docs.oracle.com/javase/specs/jls/se21/html/jls-12.html#jls-12.5)、[实例方法覆写](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.8.1)和[运行时选择](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4.4)。源码子集只处理其中明确的场景。

## 已存证据

[独立手标题卡](hierarchy_cases.md) · [评分](hierarchy_study.py) · [取数记录](results/hierarchy/checks.json) · [上一轮容器证据](indexed.md) · [PointerBench 对照范围](pointer_bench.md)

24 道课堂题中，旧查询对 16 道普通题均未决。新查询答对全部 16 道，逐行相等关系与手标一致。两者都保留 8 道保护题。另有增量测试只替换父类源码，更新快照和全新快照结论相同，原快照不变。

固定的 PointerBench 资料包含 120 对引用。原协议排除的 46 对原样保留，33 个位置其余 74 对按相同口径计分。已屏蔽答案文本。此组已用于开发诊断，属于公开回归。

| 方式 | 可能别名答对 / 26 | 分离答对 / 48 | 未决 | 相反 |
|---|---:|---:|---:|---:|
| 既有合并结果 | 20 | 32 | 22 | 0 |
| 新查询独立结果 | 12 | 28 | 34 | 0 |
| 评测脚本合并 | 22 | 36 | 16 | 0 |

合并沿用 [local_identity](local_identity.py) 的规则，冲突退回未知。新增六对，没有旧结论丢失或冲突。单次请求只运行所选查询，不能把脚本合并后的得分当作这个接口的单独得分。旧版中有些题在正常执行到达方面存在疑问，保留历史分母与结论，不从别名结果推断可达性。

Linux 各位置新建 Inspector 的一次交错测量，24 份教学源码为 20.4 ms 和 82.9 ms，公开组为 52.1 ms 和 46.0 ms，分别对应默认与新查询。小样本不足以推断加速。`python -m evaluation.quality.hierarchy_study` 离线回放，重新采集需指定 `--capture 新目录 --pointer 已校验的上游目录`。
