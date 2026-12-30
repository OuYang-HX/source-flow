# 已解封的 Java 返回表达式课堂回放

本目录保留双向首次回答，包括每个选区的原始响应、评分、计时、复查异常和汇总。压缩前后的 SHA-256 均在 [history.json](history.json) 中。试题和人工标签见[固定清单](../../return_evidence.json)，判定方式见[预登记](../../return_evidence.md)。全部是独立手写的绘图计数微例，公开后属于可见回归集。45 个快照共 110 个查询，同一快照中的位置不相互独立。结果不用于估计其他项目的正确率。

## 两次查询方向一致

|指标|基线|冻结候选|
|---|---:|---:|
|有确定值域的位置中数值精确|97 / 97|97 / 97|
|逐选区调用位置集合正确|95 / 97|97 / 97|
|逐选区完整目标声明集合正确|97 / 97|97 / 97|
|直接返回表达式应有位置命中数|15 / 106|106 / 106|
|内层数据依赖返回表达式应有位置命中数|0 / 43|43 / 43|
|仅参与选择分支的返回表达式命中数|0 / 4|4 / 4|
|仅求值、无结果依赖的返回表达式命中数|0 / 4|0 / 4|
|逐选区返回表达式集合符合值依赖|10 / 97|97 / 97|
|数值、存储类型与证据均正确|10 / 97|96 / 97|
|另要求覆盖所有已求值位置|9 / 97|91 / 97|
|保护题正确退让|10 / 13|10 / 13|
|全部位置严格通过|20 / 110|106 / 110|

86 个位置严格通过状态改善，20 个持续通过，4 个持续未通过。没有从通过退步的位置。两版都将 3 个参数类型不可适用的单声明调用判为已有确定值。即使位置证据完整，也不能据此认定这些绑定正确。

- scene033/site1 把 int 实参传给 short 形参，scene035/site1 把 int 实参传给 boolean 形参，scene045/site2 把 long 实参传给 int 形参。两版均不当地给出目标和值，基线给出其中两处的返回表达式，候选给出三处。候选在第三处增加了不正确的返回点证据。
- scene007/site2 的相关布尔实参对应值集为 9 和 12。两版均得到正确的有限集合，但未给出 int 存储类型，仍未严格通过。
- scene028/site1 和 site2 的基线均报告了未选中的分支调用，候选未重复这一问题。

同位置立即复查、查完其他选区后复查以及正逆序首答均一致，无查询异常。本轮正序先运行基线，再运行候选，逆序交换两侧先后。原始耗时以纳秒保存。下表按两次观察的范围列出微秒，包含每轮第一次加载带来的开销，不能作为置信界或稳定的性能承诺。

|项目|基线 p50 / p95|候选 p50 / p95|
|---|---:|---:|
|每个快照首个位置，含构建|770–1237 / 2071–3282|1085–1766 / 3766–5060|
|同快照其余位置首查|113–192 / 335–477|129–228 / 423–555|
|原位立即重查|16–28 / 25–38|20–36 / 37–68|

## 只用标准库重算原始首答

从项目根目录运行以下代码。它不调用分析器，也不执行任何课堂程序。

```sh
python -B - <<'PY'
import gzip, json
from pathlib import Path
from hashlib import sha256
from evaluation.quality import return_evidence as q

root = Path(q.__file__).parent / "results" / "return_evidence"
data = json.loads((root / "history.json").read_bytes())
assert sha256(Path(q.__file__).read_bytes()).hexdigest() == data["scoreSha256"]
rows = q.manifest()
assert q.digest(rows) == data["manifest"]
seen = {}
for name, saved in data["measurements"].items():
    arm = name.split("-")[0]
    compressed = (root / name).read_bytes()
    assert sha256(compressed).hexdigest() == saved["compressedSha256"]
    raw = gzip.decompress(compressed)
    assert sha256(raw).hexdigest() == saved["rawSha256"]
    result = json.loads(raw)
    assert result["engine"] == data[arm] and result["manifest"] == q.MANIFEST
    assert q.digest(result["answers"]) == saved["answerDigest"] == result["answerDigest"]
    assert not result["mutations"]
    assert seen.setdefault(arm, result["answers"]) == result["answers"]
    actual = q.score(rows, result["answers"])
    assert q.digest(actual) == q.digest(result["score"])
    assert actual["totals"] == data[arm + "Totals"]
    print(name, actual["totals"]["strict"], actual["totals"]["withheld"])
print(data["paired"])
PY
```
