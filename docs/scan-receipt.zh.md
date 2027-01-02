# 用扫描收据核对 review 输入

在 CI 中，扫描器成功且零命中、扫描中断后留下空文件，都可能产生空的 NDJSON。可给使用命中记录的 `review` 命令加上 `--scan-receipt receipt.json`，要求生产者明确声明扫描完成，并核对记录、规则摘要和 Git 快照是否相符。

## 扫描端

仅在扫描器确认所有选定文件都已成功处理、记录输出已写完后生成收据。用本次扫描实际读到的 Git blob 和写出的记录原始字节。不要在消费端根据待检查的输入补造收据。扫描超时、跳过文件或只得到部分输出时，应让流水线失败。

例如，以下函数用于比较两次提交中画图函数的命中。传入的 `pair` 是扫描器使用的 `GitPair`，两份记录来自对各自文件集的扫描，`rule_bundle` 是两次扫描共同使用的完整规则和配置的确定性字节表示。

```python
import json
from hashlib import sha256
from pathlib import Path
from jstring.review_receipt import completed_side

def write_receipt(pair, before_bytes, after_bytes, rule_bundle):
    rules = sha256(rule_bundle).hexdigest()
    receipt = {
        "schemaVersion": 1,
        "before": completed_side(pair.base_id, pair.before, before_bytes, rules),
        "after": completed_side(pair.head_id, pair.after, after_bytes, rules),
    }
    Path("receipt.json").write_bytes(json.dumps(receipt).encode("utf-8"))
```

```sh
source-flow review --base HEAD~1 --head HEAD --match \
  --before before.ndjson --after after.ndjson --scan-receipt receipt.json draw.py
```

若只提供当前侧的记录，把收据的 `before` 设为 JSON `null`，并省略 `--before`。即使指定了 `--base`，此时也只核对当前侧。若提供了基线记录，即便命中数为零，也必须填写基线侧对象。

## 增量扫描收据

搭配 [`--after-changes`](pr-guide.zh.md#新版只扫变动文件) 时，`before` 仍绑定完整基线，`after` 只绑定必须重扫的新版文件和本次扫描输出。生产者在所有目标都扫描成功后构造下列对象。`rules` 是两次定位使用的相同规则和配置摘要。

```python
from jstring.review_delta import changed_sources

targets = changed_sources(pair.before, pair.after)
receipt = {
    "schemaVersion": 1,
    "before": completed_side(pair.base_id, pair.before, before_bytes, rules),
    "after": completed_side(pair.head_id, targets, changes_bytes, rules),
}
```

未变文件的旧命中由工具校验并合并，不能再写入 `changes_bytes`。收据核对的是生产者提供的声明和输入一致性，无法证明外部扫描器本身没有遗漏。

## 格式与边界

收据为单个 UTF-8 JSON 对象，顶层只含整数 `schemaVersion`（值为 1）、`before` 和必填对象 `after`。任何层级都不能有重复键。每侧对象恰含以下字段，所有 SHA-256 均用 64 位小写十六进制表示。

| 字段 | 核对内容 |
| --- | --- |
| `status` | 仅接受字符串 `complete` |
| `commit` | 该侧完整 Git 提交 ID，40 或 64 位小写十六进制 |
| `files` | 从仓库相对路径到文件 SHA-256 的对象。用 `/` 分隔，包含该侧存在的全部显式文件，包括零命中的文件。新增或删除的文件只在存在的一侧列出 |
| `recordsSha256` | JSON 数组或 NDJSON 原始字节的 SHA-256。空格和换行也参与计算 |
| `records` | 过滤前的整数记录数。每条记录的 `file` 必须出现在该侧 `files` 中 |
| `rulesSha256` | 生产者声明的规则摘要。提供两侧时必须一致 |

收据与记录、绑定、契约共用 `--input-bytes` 预算，所有输入中最多一项可用 `-`。双侧命中数也一起受 `--max-records` 限制。`--units` 不接收收据。带收据时，扫描端应先统一记录中的路径为仓库相对路径，使用 `/` 分隔，去掉开头的 `./`。先做路径规范化，再对实际交付的记录字节计算摘要。摘要核对失败时命令以非零状态退出，标准输出不产生部分报告。成功报告与上下文页保留 `scanReceipt` 摘要。

文件须为 UTF-8，直接对 Git blob 字节计算摘要，不转换换行。零命中可用 `[]` 或零字节 NDJSON。校验成功返回的摘要只含版本、`status` 值 `consistent` 和核对的侧数 `sides`。

收据没有签名。校验器无法独立验证规则摘要的来源、扫描器是否实际执行了所有规则，或生产者是否漏报了命中。能同时替换记录和收据的人也能让两者一致。流水线仍需信任扫描任务并保护产物来源。
