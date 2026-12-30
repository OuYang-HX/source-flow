# 联合谓词表的独立验收

[预登记的协议和计分方法](../../predicate_transfer.md)采用自写的坐标、画布和色彩表达式。冻结前只依据公开接口和语言规范生成题面与数学标签。没有读取引擎实现、引擎测试或其他题集。题面只作为文本输入，没有运行、编译或导入这些函数，也没有连接数据库。正向和反向各自启动独立进程执行一个面板，单核运行。一次请求的所有计分项均保留。

## 观察

|面板|契约|严格符合的确定表|逐坐标符合|不支持的语义按约退让|无效或超限返回未决|无效或超限抛出 ValueError|
|---|---:|---:|---:|---:|---:|---:|
|十种过程语法|414|308 / 308|5,516 / 5,516|66 / 66|32|8|
|SQL|78|62 / 62|650 / 650|10 / 10|5|1|

- 过程组的 308 张表分别有 110 张恒真、88 张恒假、110 张混合。坐标按原始闭区间顺序取值，1,716 个点为真、3,800 个点为假。
- SQL 的 62 张表有 6 张恒真、8 张恒假、8 张恒为 SQL UNKNOWN、40 张混合。158 个点为真、256 个点为假、236 个点为逻辑 UNKNOWN。55 个带 WHERE 的契约合计 607 点，通过 139 点。另 7 个布尔投影契约共 43 点，passed 为 null。
- 两个面板均无未观测点、位置错配、错误确定或预期之外的异常。四份记录的 changes 为空。正序和逆序按原编号对齐后，应答和评分均逐字节一致。相同源码换域、立即复查、其他域查询后再复查，均未观测到结果变化。
- 9 个被入口拒绝的请求单独保留。过程组 8 个来自超出统一输入边界的区间，SQL 的 1 个来自越界整数列值。校验错误仅记异常类型和是否属于 ValueError，不记录本机路径或异常文本。其他 37 个无效或超限请求得到有理由且无残留位串的未决，应与 76 个语义未决保护分开理解。
- 过程组与 SQL 组正反序应答的内容摘要分别为 `da8e6f2f309c1995f7607d24bb16f5040e2a2f584330fd7e3c62a5f9d0a93b93` 和 `957d35623bb4da3b6a6933acd7d3d803e195e03542b5dd237c10c31cee03689f`。每份原始文件包含计时，文件摘要各不相同。

不同语法复用若干数学关系。同一源码上的多个契约、同一表中的多个坐标及两种执行顺序存在关联，不能视为等量独立程序。结果仅适用于本次封闭范围。未决组验证公开子集的分析边界，不对范围外表达式断言其运行时一定失败。两组均只测同一个冻结引擎，不能据此计算跨版本提升。

## 延迟

下表按微秒取整，单元格内分别为最近秩 p50、p95。峰值列用毫秒。新快照首查包括构造 Inspector 的时间，同快照换域为后续每个契约的首次调用，复查为同一契约立即重查。每个顺序的样本数依次为过程组 148、266、414，SQL 组 37、41、78。换域后最终回查只核对一致性，未计时。

|面板及顺序|新快照首查 µs|同快照换域 µs|立即复查 µs|首查峰值 ms|
|---|---:|---:|---:|---:|
|过程正序|298 / 977|107 / 156|112 / 332|65.69|
|过程逆序|299 / 727|107 / 333|112 / 320|60.94|
|SQL 正序|168 / 566|92 / 126|93 / 230|52.46|
|SQL 逆序|165 / 545|91 / 146|94 / 166|52.79|

四次运行的首查峰值均远高于 p95。这组小规模计时未分离各类初始化成本。原始纳秒记录可复核分位数和极值，不能外推其他机器或一般工程的延迟。

## 离线复核

冻结引擎的 Python 文件摘要为 `aa54cb77aaf3309c4d4dad389d97ccdd45418a6f28ad4c189cdd52b7374b6f9b`。原始[预登记清单](registration/locked.sha256)的 SHA-256 为 `1dd9c4616e3352cddfe39b10a43ad55c30c9ebb1fd5f852be947af3272d9ceb2`。清单中两个生成阶段的相对文件在本归档映射至 registration 目录，[注册时的生成器原件](registration/register.py.gz)保留原始字节。可导入的 [数学标签生成器](registration/register.py) 仅移除文件末尾的一个空行，复核时先逐字节核对。生成器只处理自写公式和文本坐标，复核脚本在内存中重新生成两组清单，不改写文件。

在仓库或本归档根目录使用 Python 3.10 以上版本。以下步骤仅需标准库，不导入分析引擎。

```sh
python -B -m unittest discover -s tests -p test_predicate_transfer.py
python -B -m evaluation.quality.results.predicate_transfer.verify
python -B -m evaluation.quality.predicate_transfer --rescore evaluation/quality/results/predicate_transfer/sql-forward.json.gz
```

[复核脚本](verify.py)检查预登记文件、数学标签、四份原始应答的压缩前后哈希、契约编号、逐项评分、汇总及计时统计。全部采集的摘要和按语言分组的计数在 [history.json](history.json)。[过程正序](portable-forward.json.gz)、[过程逆序](portable-reverse.json.gz)、[SQL 正序](sql-forward.json.gz)、[SQL 逆序](sql-reverse.json.gz) 均为首次采集文件的无损压缩。

## 重新采集

使用含相同冻结引擎与解析器依赖的环境，在根目录运行[重采脚本](../../predicate_transfer.py)。下列命令独占创建新文件，不覆盖首次记录。重采计时因运行环境而异，应按 answerDigest 和 changes 比较输出。

```sh
DIGEST=aa54cb77aaf3309c4d4dad389d97ccdd45418a6f28ad4c189cdd52b7374b6f9b
for group in portable sql
do
  python -B -m evaluation.quality.predicate_transfer --engine "$DIGEST" --panel "$group" --out "$group-new-forward.json"
  python -B -m evaluation.quality.predicate_transfer --engine "$DIGEST" --panel "$group" --reverse --out "$group-new-reverse.json"
done
```
