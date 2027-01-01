# 同一次调用的两个引用是否指向同一个对象

`object_paths` 新增可选 `scope="arguments"`。它回答指定入口和观察约定下的引用关系。两个实参分别能取到相同的一组对象，并不说明它们在同一次调用里重合。下面两次访问的左右集合都是 {a,b}，逐次配对可知始终分离。

```python
from jstring import Inspector, Request

source = """class Page {
    static void paint() {
        Object a = new Object(), b = new Object();
        panel(a,b);
        panel(b,a);
    }
    static void panel(Object x, Object y) { show(x,y); }
    static void show(Object x, Object y) {}
}"""
call = b"show(x,y)"
start = source.encode().index(call)
options = dict(scope="arguments", entry="paint", observer="show")
request = Request("Page.java", start, start+len(call), "object_paths", options)
fact = Inspector({"Page.java":source}).decide(request).answer["facts"]["object_paths"]
assert fact["relation"] == "distinct" and len(fact["observations"]) == 2
```

使用 ast-grep 时选中完整调用，不要选分号。`observer` 由调用者声明为只求两个参数值、正常返回且无其他效果的角色，允许简单名称或 `Type.method`。带类名时需要提供对应类。找到的声明须为唯一、静态、空体、返回 void、接收两个引用的方法。没有声明的简单名称视为外部提供的观察角色。不要把有实际行为的业务调用标成观察角色。

## 结论和边界

- `must` 表示每次到达时左右引用相同，`distinct` 表示每次都不同，`may` 表示两种情况都见过。布尔输入、分配位置、访问次数和调用路径见 `inputFlags`、`observations`、`allocations` 和 `calls`。单次入口的不同布尔输入分开模拟，不跨输入比较分配编号。
- `unknown` 包括无到达、空引用、未证明的实参或调用、有歧义的名字、超出预算。某次成功后出现未建模操作也会撤销整项结论。保留原本检视队列，由调用者另行解释。引用分离不能证明任意外部输入安全。
- 假设提供普通有效 Java 源码，目标入口为观察点文件中唯一同名的顶层类静态方法。至多五个独立布尔参数，其他引用参数作为不透明值。每条路径至多 12 层调用、64 个调用上下文、32 个对象、64 个字段与数组槽，跨输入最多 96 个分配记录，另有 16,384 单位工作上限。
- 在这个边界内支持字段、静态初始化、单层成员类、单继承与简单接口、已证明的虚调用、一维引用数组、转型、显式异常的捕获重抛及 finally。构造有副作用的父类、隐藏字段、复杂重载、库原生行为、反射、并发和模式绑定保留未知。按 Java 规范的[类初始化顺序](https://docs.oracle.com/javase/specs/jls/se21/html/jls-12.html#jls-12.4)、[数组访问](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.10.4)和[简单赋值](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.26.1)处理已支持的子集。默认查询和旧策略均保留。

## 公开教学集

[预登记](qilin_plan.md) · [Qilin 微型测试原始版本](https://github.com/QilinPTA/microben/tree/92851612b0a41a6c979efb2d6caac3b282a45077) · [清单、位置与逐项答复](results/qilin_source/) · [评分与复核](qilin_report.py)

登记提交 `28afe48e3087`，候选提交 `0137907e9e2f`。94 份文件只读源码，按目录家族留出。遮去两种标签后，ast-grep 在两端各定位 347 次方法调用。全部 148 个带标注的观察点均在其中，另有 199 次无标签调用，没有负例依据。旧列用 `aliases` 和 `identities` 合并，候选列独立按访问配对。以下按原标注计数，可能重合视为正类。

|样本|方法|一致|标重合答分离|标分离答重合|未知|
|---|---|---:|---:|---:|---:|
|校准 91|旧|11|1|1|78|
|校准 91|成对观察|27|1|0|63|
|留出 57|旧|7|0|0|50|
|留出 57|成对观察|34|0|0|23|
|全部 148|旧|18|1|1|128|
|全部 148|成对观察|61|1|0|86|

- 候选在 94 个重合标签中给出 35 个重合、1 个分离、58 个未知。在 54 个分离标签中给出 26 个分离、28 个未知。全部未知里 84 个不支持、2 个预算耗尽。这里的分母是公开别名标注，无法外推实际项目的误报率或漏报率。
- 旧未知转一致 47 个，原先一致转未知 4 个。旧有两处相反判断在候选中转未知。候选新增一处与标注相反，计入退步，不调规则或改标注。留出独立新增 28 个一致、损失 1 个。此后只作回归。
- 119 个双标识符位置中，候选 49 个一致、70 个未知。29 个其他表达式中 12 个一致、1 个相反、16 个未知。另有[手写教学题](pair_canvas.py) 20 道，6 同一、6 分离、4 混合、4 应保留未知，均符合预期。它们不计入上表或 CWE 编号。
- Linux 和 Windows 的全部逐项答案及证据摘要一致。在冻结快照上各一次按位置逐个求解，旧与候选 Linux 为 115.92 和 192.63 毫秒，Windows 为 253.97 和 421.60 毫秒。包含创建 Inspector 与核对单项答复，排除加载语料和定位。候选增加了工作量，默认模式不启用。该样本很小，另用[多选点工作负载](visit_batch_plan.md)检验批量成本。

在仓库根目录执行 `python -m evaluation.quality.qilin_report` 可离线复核两端记录。完整源码复核需安装项目依赖和 ast-grep，将上游按所列修订检出并保持字节不变，再执行 `python -m evaluation.quality.qilin_report /path/to/microben`。只做语法分析，不构建或运行上游项目。
