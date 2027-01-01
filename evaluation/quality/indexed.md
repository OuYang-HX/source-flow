# 0.89 · Java 容器里的引用身份

[契约实现](../../jstring/indexed_objects.py) · [手标练习](indexed_cases.md) · [对照脚本](indexed_study.py) · [原始证据](results/indexed/checks.json)

`object_paths` 现在可显式指定 `{"storage":"indexed"}`。可选择语句内的一个完整调用，结果描述该语句正常结束之后的关系。例如下面查询绘图标记 `done()` 之后，`before` 与 `after` 是否仍引用同一个对象。

```python
from jstring import Inspector, Request

src = """import java.util.ArrayList;
class Tile {
  static void done() {}
  static void paint(boolean flip) {
    Ink a = new Ink(), b = new Ink();
    ArrayList<Ink> p = new ArrayList<>(), q = p;
    p.add(a);
    Ink before = q.get(0);
    if (flip) q.set(0, b);
    Ink after = p.get(0);
    done();
  }
}
"""
files = {"Tile.java": src, "Ink.java": "class Ink {}"}
offset = src.encode().rindex(b"done()")
req = Request("Tile.java", offset, offset + 6, "object_paths", {"storage": "indexed"})
answer = Inspector(files).decide(req).to_dict()["answer"]["facts"]["object_paths"]
```

示例中两个名字始终引用同一个容器，但被取出的元素只在 `flip` 为假时是同一份，关系为 `may`。按 `variables` 的声明编号查 `pairs`。`paths` 记录每个到达输入上的分配编号，`accesses` 记录操作位置和对应的容器编号。`review` 支持 `--match --facts object_paths --contract '{"storage":"indexed"}'`。简报仅增加操作数。未指定契约时保留[旧查询](object_paths.md)。

## 明示的存储模型

支持一维引用数组、普通 `ArrayList`、`LinkedList` 和以字符串为键的 `HashMap`。要求显式导入或可确认的完整类型名，泛型元素为已知普通类。局部声明能唯一给出元素类型时可用空菱形。列表只跟踪末尾追加、按位置读取和替换。映射只跟踪以无转义字面量为键的读写。下标为非负十进制小整数。先按求值顺序处理实参，再读取被替换的引用。参考 [Java 表达式求值顺序](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.7.4)、[List](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/List.html) 和 [Map](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/Map.html) 的约定。

沿用原对象查询的布尔路径、调用位置、构造器、字段及声明解析。容器和普通对象共享分配编号，不同输入组合独立更新。显式直接调用传递相同容器身份，允许在辅助函数中读写。假设语法和类型有效、单线程正常求值、没有未建模的外部修改。动态下标或键、顺序不定的集合、未知接收者、无法证明的调用和越界访问都不能给出完整推断。空引用或缺少对象身份的局部变量仍为未知。每条路径最多 32 个对象、64 个存储槽，最多 128 处访问证据，仍受原调用与工作量上限约束。

## 对照

64 个独立手写的课堂问题中，48 道普通题含始终相同、可能相同和始终不同三类。默认查询未解出，开启后 48 道关系和逐行身份判定均吻合。16 道保护题前后都保持未知。两分区均为 24 道普通题、8 道保护题。

[PointerBench](pointer_bench.md) 已经用于开发，沿用原 45 份 Java 文件、36 个调用点和 120 条上游断言。原规则排除 46 条，剩余 33 处的 74 对全部保留。逐字节验证输入和原结果摘要，去掉注释与答案后只做源码分析。原来三个查询的合并结果、新契约单独结果和保守合并结果分别列出。

| 证据 | 可能别名答对 / 26 | 分离答对 / 48 | 未决 | 相反或出错 |
| --- | ---: | ---: | ---: | ---: |
| 既有三项合并 | 17 | 30 | 27 | 0 |
| 新查询单项 | 13 | 30 | 31 | 0 |
| 合并后 | 20 | 32 | 22 | 0 |

按[既有对照方法](local_identity.py)合并，互相矛盾时退回未知。5 对增量来自列表和映射。没有丢失已有结论。保留上游零长数组例的原评分，同时记录新契约无法证明写入正常完成。合并仅用于这次对照，单次 `object_paths` 调用不会自动运行全部其他分析。

Linux 单轮冷查询含独立 Inspector 与结果转字典。64 个课堂位置默认 42.3 ms，带契约 74.7 ms。公开回放的 33 个位置分别为 38.6 与 42.0 ms。未计扫描和读取基准数据的成本。时间两列对应独立查询，不代表串行执行四项分析的总开销。

`python -m evaluation.quality.indexed_study` 可离线重放计分。重新收集用 `--capture 新目录 --pointer 上游固定版本根目录`，见[输入摘要和版本](pointer_bench.md)。不需要构建或运行 Java。
