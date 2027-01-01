# 分层名称的起点和上行预算

[登记和各编号所指的练习](album_names_plan.md) · [题卡及回包](results/album_names) · [独立词法数据](results/album_reference) · [使用入口](../../docs/review-queue.zh.md)

0.160 在 `text_acceptance` 两侧支持 `hierarchy`，也可作为 `rewrite.test`。输入是从受支持的源码选择中得到的有限文字。比较约定由查询方给出。例如，虚拟画册只接受相对名称，两种约定分别允许一次或零次无法抵消的上行。

```json
{
  "actual": {"kind":"hierarchy","style":"slash","anchors":["relative"],"maxAscents":1,"form":"any"},
  "expected": {"kind":"hierarchy","style":"slash","anchors":["relative"],"maxAscents":0,"form":"any"},
  "relation": "excess"
}
```

- `slash` 认斜线，允许指定 `relative`、`root`。`portable` 还认反斜线，区分双分隔符起点 `double-root`、ASCII 单字母加冒号的相对起点 `volume` 及其后接分隔符的 `volume-root`。`anchors` 是可接受的非空子集。
- 顺序折叠名称。忽略空段和单点，遇父段优先弹出上一普通段。无段可弹时将上行次数加一，后来写入普通段也不会撤销这次计数。`maxAscents` 允许 0 到 32。根内折叠时依旧记录试图越过根的上行。`form=any` 只看起点和上行上限，`clean` 还要求原文字等于用斜线拼成的规整形式。比如 `sky/../blue` 与 `blue` 的上行计数都为零，只有后者已规整。
- 分段仅一次，最多 4096 个码点，另扣共享识别预算。不接触宿主文件系统。未确认真实目录、链接、编码转换、系统盘符、目录服务或调用方落实了这些条件。遇到空字符、超限和不明输入保留复核。

## 定位与复核

冻结提交 `51e62703`。每个条件主题在每种语法中各 12 题。实际行、预期行、分歧行全部一致才计为答对。需复核为正类。保护项另列。原队列保留全部命中。

| 分区 | 常规题 | 原 TP / FP / FN / TN | 新 TP / FP / FN / TN | 守护留审 |
| --- | ---: | --- | --- | ---: |
| 校准 | 825 | 495 / 330 / 0 / 0 | 495 / 0 / 0 / 330 | 165 / 165 |
| 留出 | 825 | 495 / 330 / 0 / 0 | 495 / 0 / 0 / 330 | 165 / 165 |

1,980 个位置全部到达，1,650 个常规位置答对，330 个守护位置未知并留审。标注范围 1,980 → 1,320 条。另有 300 个未标注候选，全部保留时整批 2,280 → 1,620 条，减少 28.9%。标注简报由 1,480,728 降至 1,107,519 个非空字节。Linux 单轮定位 343.6 ms、独立查询 1,259.2 ms、筛选简报 117.6 ms。仅新增 165 个条件练习格子，不能用于估计真实软件的检出率。

## 外部对照与复核

两平台对 [Go 1.23.6 的 path.Clean 数据表](https://github.com/golang/go/blob/go1.23.6/src/path/path_test.go)全部 36 个条目的规整文字逐一核对。另对 21,875 个程序生成的名称通过 `posixpath.normpath` 独立核验起点、无法抵消的父段计数、规整文字。两者均无差异，Linux 与 Windows 的结果摘要相同，纯折叠部分用时分别为 25.6 和 40.1 ms。Go 只作斜线规整文字的参照。组合对照中的起点是生成时已知的标签，不从参照库推导平台盘符语义。

用 `python -m evaluation.quality.album_names_study` 离线复核标注位置。`python -m evaluation.quality.album_reference` 检查两端记录及生成输入。独立复测可将原始 Go 数据文件路径传给 `album_reference.run`，只读取固定哈希的文字表。
