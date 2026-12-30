# Java 字段、分派和 SQL 存储

遇到一个 Java 表达式，先按原流程查询。若 `inferred_constraints` 只能给出整数的类型范围，且接收者可能在局部分支中创建，可以用 `receiver_constraints` 追问。遇到 SQLite 写入则须由调用者提供列契约。两项查询均只读源码，不运行任何被测程序或语句。

## Java 的两种选择

在同一个对象上，父类和子类可能分别声明了同名字段。根据 [JLS 15.11.1](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.11.1)，字段选择取决于限定表达式的编译期类型。[字段解析](../../jstring/field_types.py)保留声明位置、局部推导类型、嵌套字段路径及显式转型。对象身份和字段声明共同确定存储位置。对写入和调用摘要也使用此身份。

[已知错误复现](field_changes.py)中，先给 `b.x` 写入 2，再给 `((Tray)b).x` 写入 4。若转型和方法均正常完成，读取父类的 `b.x` 应为 2。旧版的 `state` 和 `inferred_constraints` 均答 4，本版答 2。对应的对象例子也从错误的确定别名 `b,x` 改为 `a,x`。另一组[独立字段练习](java_field_exercises.py)共 48 题，隐藏和继承各 18 题，对照 12 题。`inferred_constraints` 从 48 个未决到 48 个精确，`state` 对这组仍全部未决。这组只测新增判断，旧版并未对它们给出错误定值。

调用沿另一套规则处理。先确定签名，再对已知对象按 [JLS 15.12.4.4](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4.4)在支持的类层次中选实现。合并分支时最多保留四个具体分配点。所有目标和返回值必须可解释。多目标不产生唯一对象供后续强更新使用。超出上限、开放形参或缺少实现时，不凭已见子类猜测其余可能性。多次读取之间的路径相关性可能丢失。

```python
from jstring import Inspector

java = """class Brush { int width() { return 1; } }
class Dot extends Brush { int width() { return 2; } }
class Line extends Brush { int width() { return 4; } }
class Drawing {
    int draw(boolean flag) {
        Brush b;
        if (flag) b = new Dot(); else b = new Line();
        int w = b.width();
        return w;
    }
}
"""
start = java.encode().rindex(b"w;")
fact = Inspector({"Drawing.java": java}).at(
    "Drawing.java", start, start + 1, facts="receiver_constraints"
)["facts"]["receiver_constraints"]
assert fact["complete"] and fact["values"] == [2, 4]
```

[登记方案](receiver_plan.md)先冻结引擎，再导入独立题目，保留原查询和原评分。工具只在补充采集时替换查询名，[适配器](receiver_query.py)把结果键名还原，并反向核验每次响应的摘要。两种方向均复查，未改规则或预算。

| 练习 | 有限位置 | 原查询联合精确 | 新查询联合精确 | 新查询偏宽 | 新查询未决 | 其他输入保持未决 |
|---|---:|---:|---:|---:|---:|---:|
| [独立的 59 个快照](receiver_joins.md) | 72 | 2 | 54 | 1 | 17 | 10/10 |
| [早期对照](receiver_sanity.md) | 101 | 36 | 53 | 1 | 47 | 12/12 |

联合精确要求整数结果、调用、全部实际方法和返回表达式的位置均正确。第一组按实现数分开，单一实现 11/19，两个实现同值 6/8、异值 24/29，更多实现 13/16。7 个开放输入、3 个残缺上下文单列。两组都没有排除真值的断言。原查询在 0.32 和本版的响应摘要一致。有限课堂题的精度不能推断产品告警的误报率或漏报率。

## SQLite 写入

```python
from jstring import Inspector

sql = "INSERT INTO dots(ink,x) VALUES (7,'025');"
start = sql.encode().index(b"'025'")
fact = Inspector({"dots.sql": sql}).assess(
    "dots.sql", start, start + 5, fact="storage_values",
    contract={"table": "dots", "write": "sqlite-ordinary-insert",
              "columns": {"x": "INTEGER", "ink": "TEXT"},
              "expected": {"x": ["INTEGER"], "ink": ["TEXT", "NULL"]}}
)["facts"]["storage_values"]
assert fact["complete"] and fact["storageClass"] == "INTEGER"
assert fact["comparison"] == "within"
```

[支持的字面量和假设](storage_values.md)限定在成功写入普通 SQLite 表的情形。列亲和性由契约明确给出。`expected` 可省略，给出时必须覆盖全部目标列。存储类是否满足要求取决于业务约定。请单独审核这些前提。

- [初次契约对照](sql_contract_transfer.md)中 48 个判定位全部未通过原位置评分，5 个保护位通过。原检查将列的 `byteOffset` 当作整数，接口给出半开区间。首次失败保留。[追加核查](storage_ranges.py)在原响应上按起止位置核对，48 个对齐，这项事后核查不计入成绩。
- [新登记的区间对照](sql_range_exercises.md)有 21 份输入。[原定位规则](results/storage_values/locator.yml)共匹配 46 次，命中 42/42 个判定位和 2/6 个保护位。另有两处匹配在指定选区外。按精确位置核对 19 个超出约定、23 个满足约定、6 个明确未决，均与预期一致。只用这一组填充 [CWE-1478](https://cwe.mitre.org/data/definitions/1478.html) 的 SQL 条件练习，保守送审仍保留所有 23 个负例。

[累计目录](results/joins/overview.csv)有 957 个现行编号，6 个有独立队列评分，103 个有条件事实，79 个只有语法练习，769 个待验证。10,527 个编号与语法组合中，6 个有独立评分、601 个有条件事实、666 个有语法例对、263 个注明选定构造不适用、8,991 个待验证。没有把语法匹配和有条件的事实算成缺陷检出。

## 耗时与复查

[原始时间和文件摘要](results/joins/verification33.json)保留 192 组配对的 `state` PR 和专项查询。Linux A 单文件 Python、100 个函数中改 1 个，0.32 → 0.33 中位数 20.996 → 21.122 毫秒，P95 为 27.650 → 26.616。混合语言 300 个 `state,constraints` 查询首次中位数 141.090 → 141.805，P95 为 161.802 → 166.495。脚本和样本见 [0.32 口径](scaling.md)。这些观察不能排除轻微退步。

[专项成本](receiver_cost.md)在热进程里分别新建 Inspector。一个 100 方法的 Java 文件，每个位置由两个分支为对象赋值。24 轮交替顺序，单位为毫秒。两列首查分别为原查询与新查询的批次中位数。100 处首查的完整答案从 0 个到 100 个，不能用这组时间比较等量工作的速度。

| 平台 | 1 处首查 | 100 处首查 | 新查询 100 处 P95 | 新查询 100 处原视图复查中位数 |
|---|---:|---:|---:|---:|
| Linux A | 2.281 → 2.619 | 62.578 → 91.142 | 106.402 | 1.233 |
| Linux B | 4.505 → 5.050 | 109.180 → 154.324 | 157.448 | 1.921 |
| Windows | 4.360 → 4.853 | 99.422 → 139.493 | 147.427 | 1.847 |

三机在冻结的引擎版本上各运行 2,638 个测试，无跳过。此前 320 份历史结果分别与 [0.31](results/joins/equivalent33.json) 和 [0.32](results/joins/direct33.json) 比较。相对 0.32 有 73 份文件的原始摘要不同。验证引擎标识及派生摘要并按原协议复算后，没有判断、得分或证据位置变化。没有重跑完整外部语料，也未用这些检测改写历史的六类 Java 分数。

[Rust 局部切片试验](drawing-slice/README.md)在 ast-grep 的同一棵树上回溯绘图参数。26 份输入、28 个匹配中 9 个解出、17 个不支持、2 个超预算。9 个可比结果与独立标签及 Python 的两种视图一致。每批 416 份内存输入，复用树和重解析再映射的中位耗时为 21.876 和 35.166 毫秒。两条路径用同一 Rust 求解器，不能用此结果推算整体换语言的收益。[独立复核](drawing-slice/supplement.py)还检查了四种记录错误与五对预算边界。

```sh
python -B -m unittest discover -s tests -p test_join_release.py
python -B -m evaluation.quality.catalog 1478 sql
python -B -m evaluation.quality.joins
python -B -m evaluation.quality.joins --live
python -X utf8 -B evaluation/quality/drawing-slice/supplement.py
```

默认离线读备案。`--live` 用当前引擎比对原始响应。要重查 SQL 定位，还需设置 [SQL 语法目录](../cwe/catalog.md)并附加 `--scanner` 指向 ast-grep 0.51.4。Rust 的新增采集需要独立实验工具链，常规使用及离线复核无需 Rust。
