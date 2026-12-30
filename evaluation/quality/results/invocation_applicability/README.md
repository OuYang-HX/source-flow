# 已解封的 Java 单目标调用适用性验收

本目录中的四份 gzip 分别保留每个引擎的首次正序与逆序结果。每份压缩前后摘要、引擎和登记指纹、计时、逐项问题及变化见 [history.json](history.json)。材料为独立手写的静态教学文本。公开后视为已见回归。原始输入与标签见[清单](../../invocation_applicability.json)，评分标准见[预登记](../../invocation_applicability.md)。

## 结果

|项目|原引擎|冻结候选|
|---|---:|---:|
|有解位置的精确值集与区间|41 / 41|37 / 41|
|有解位置的返回存储类型|31 / 41|37 / 41|
|必需外层调用位置|41 / 41|37 / 41|
|必需外层完整声明位置|41 / 41|37 / 41|
|必需外层返回表达式位置|43 / 43|39 / 43|
|数据依赖内层调用位置|12 / 12|12 / 12|
|数据依赖内层声明、返回表达式位置|10 / 10、10 / 10|10 / 10、10 / 10|
|有解位置严格通过|31 / 41|37 / 41|
|不适用保护正确退让|4 / 31|31 / 31|
|证据不足保护正确退让|3 / 8|8 / 8|
|仅有类型全域时正确退让|2 / 2|2 / 2|
|错误确定|32 / 82|0 / 82|
|全体严格通过|40 / 82|78 / 82|

按调用位置配对，38 个改善，40 个持续通过，4 个持续未通过。所有从严格通过到未通过的退步为零。**仅看严格通过会漏掉 4 处实际损失**。item013 至 item016 的静态类型组合均属于 [JLS 21 §5.1.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.2) 所列基本类型拓宽。原引擎给出了正确的值和位置，但没有存储类型，因此原本就未严格通过。候选全部退让，连原本正确的数值与相应位置也未给出。

|位置|调用转换|应得整型返回值|
|---|---|---:|
|item013|int → float|17|
|item014|char → double|13|
|item015|long → float|18|
|item016|float → double|7|

四个目标均返回与该参数无关的整型常量。检验的是合法调用与整型返回事实，不要求分析任意浮点运算，也不据此推断原始数值在任意拓宽中都能保持精度。

## 重现性

同一单核上正序先运行旧侧再运行候选，逆序交换两侧先后。两版同位置复查均稳定，正逆序首答和评分按题号复排后完全一致，无查询异常。计时范围为两次观察的最小值与最大值，单位为微秒，含每轮首次导入的影响。仅供描述这组小型练习的成本。

|度量|原引擎 p50 / p95|候选 p50 / p95|
|---|---:|---:|
|新快照首查|513–586 / 1015–1033|475–536 / 1002–1013|
|同位置重查|16–18 / 30–32|16–16 / 23–26|

以下命令在项目根目录使用标准库重算所有原答，不调用分析器。

```sh
python -B - <<'PY'
from pathlib import Path
from hashlib import sha256
import gzip
import json
from evaluation.quality import invocation_applicability as q

root = Path(q.__file__).parent / "results" / "invocation_applicability"
data = json.loads((root / "history.json").read_bytes())
assert sha256(Path(q.__file__).read_bytes()).hexdigest() == data["scoreSha256"]
assert q.digest(q.panel()) == data["manifest"]
saved = {}
for name, meta in data["measurements"].items():
    path = root / name
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == meta["compressedSha256"]
    assert sha256(gzip.decompress(raw)).hexdigest() == meta["rawSha256"]
    record = q.rescore(path)
    arm = name.split("-")[0]
    assert record["engine"] == data[arm]
    assert record["answerDigest"] == meta["answerDigest"]
    assert not record["changes"]
    assert saved.setdefault(arm, record["answers"]) == record["answers"]
    counts = record["scores"]["totals"]
    assert counts == data[arm + "Totals"]
    print(name, counts["strict"], counts["withheld"])
print(data["paired"], data["lostExactValues"])
PY
```
