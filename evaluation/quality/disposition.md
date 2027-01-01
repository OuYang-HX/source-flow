# 0.92 · 追踪副本、归还义务和资源用量

[问题与人工清单](disposition_cases.md) · [扫描规则](results/disposition/calls.yml) · [固定评分](disposition_study.py) · [观测](results/disposition/checks.json)

在 [handle_state](handle.md) 中选择完整调用。每次获取产生新身份，复制保留身份。辅助函数按实际参数替换形式参数，按原顺序应用操作。以下五个问题复用这段历史，按需选择其中一个。

```python
from jstring import Inspector, Request

code = """def issue(n): return n
def retire(x): pass
def color(x): pass
def finish(x):
    saved = x
    retire(saved)
def paint():
    a = issue(6)
    b = a
    finish(a)
    retire(b)
"""
point = "retire(b)"
start = code.encode().rindex(point.encode())
options = dict(model="double-release", acquire="issue", release="retire", use="color")
q = Request("art.py", start, start + len(point), "handle_state", options)
answer = Inspector({"art.py": code}).decide(q).to_dict()
print(answer["answer"]["facts"]["handle_state"]["comparison"])  # present
```

| model | 观察位置 | 附加约定及返回内容 |
|---|---|---|
| double-release | release | 查看同一身份之前是否已注销。`previousRelease` 指向末次注销事件，未注销时为 null |
| wrong-family | release 或 otherRelease | 额外声明 `otherAcquire` 和 `otherRelease`。首次注销是否选错对应操作，给出两端角色 |
| uncleared-release | release | 额外声明 `clear`。初始为空，use 写入，clear 清空，首次注销时返回末次未清写入位置 |
| outstanding-end | 最后一条语句中的 use | use 是无副作用的结束标记。`outstanding` 列出正常退出前仍未归还的全部身份，含已丢失的副本 |
| peak-cost | use | 每次获取按非负整数请求量计费，归还时扣一次，最后副本丢失仍计费。返回 `current` 与 `peak`，比较峰值是否严格大于 `maximum`（0 到 1,048,544） |

未声明别名、分支、隐式回收、异常退出和外部调用不在本模型内。两个需要首次注销的问题遇到重复注销，或计费时重复扣费，都会拒答。单批按文件、函数、角色和计费模式隔离已观察的前缀。计费上限改变时重新比较。资源模型仍限制 32 次获取、96 条事件、256 个位置和 6 层辅助调用。`review --match --queue handle-state` 在略过一条否定判断前核对事件、位置和摘要字段。该队列只回答指定问题。

默认的 review 报告隐藏每次获取成本、当前用量、峰值和限制，只保留各次获取的超限标记。需要数值时，完整报告显式加 `--include-values`，或在 Python 中用 `Inspector.decide`。下方留档为 0.92 的原始课堂数据，保留了用量。

## 固定课堂样例

十种过程语法分别呈现同一组 60 张绘图题卡。校准和留出各 300 份，各有 100 个应送审、100 个不满足谓词、100 个越界保护。标记的函数只有占位定义。每份源码中只给一个完整调用人工标注。SQL 没有参加。

- ast-grep 0.51.4 按调用节点定位 2,950 个位置，其中 600 个标注位置全部命中。2,350 个未标注位置单列，不计误报。
- 两组各有 200 个确定结果与标签相同，100 个未知保留。合计待审从 600 降到 400。普通题中负例保留从 200 降到 0，正例遗漏均为 0。保护题不参与正负例计分。
- Linux 单次采集定位 146.8 ms，逐份新建 review 413.0 ms，普通和分流序列化分别为 21.8 和 58.4 ms。页面总字节从 434,250 降到 387,770，跳过空页时为 322,770。记录的是小文件测量，不能推算线上吞吐。

[226](https://cwe.mitre.org/data/definitions/226.html) 的清理顺序和 [1325](https://cwe.mitre.org/data/definitions/1325.html) 的总用量只登记显式约定下的条件事实。[401](https://cwe.mitre.org/data/definitions/401.html)、[415](https://cwe.mitre.org/data/definitions/415.html)、[762](https://cwe.mitre.org/data/definitions/762.html) 只为 C 和 C++ 登记归还义务、重复注销与配对这三项抽象条件。没有检查真实内存管理、敏感性、指针模型或运行时行为。其余语法保留协议测试数据，不据此扩充这些编号的格子。不能把这些结果解释成漏洞检出率。

`python -m evaluation.quality.disposition_study` 回放已保存的结果和实际队列。用 `--capture 新目录` 在有固定版本 ast-grep 的环境另行采集，不覆盖旧数据。
