# 同一组条件下，改动会传递到调用点吗

`value_schema` 支持可选 `flow`。例如在 JavaScript 函数中选取 `draw(m)` 整个调用。

```js
function choose(a, b, p) { return p ? a : b; }
function fill(m, p) { if (p) { m.ink = "gold"; } }
function page(p) {
  const a = {ink: "rose"};
  const b = {ink: ""};
  const m = choose(a, b, p);
  fill(m, !p);
  draw(m);
}
```

对 `review --match --facts value_schema` 传入如下 `--contract`。

```json
{"index":0,"flow":{"helpers":"direct","booleanInputs":[0]},"schema":{"type":"object","required":["ink"],"properties":{"ink":{"type":"string","minLength":1}}}}
```

`p` 为假时，返回的是 `b`，写入生效。为真时返回 `a`，保留原色。
两种输入都满足条件。把 `fill(m, !p)` 改成 `fill(m, p)`，第一种输入不再满足，`matching` 为 `[0]`。
`reached` 只列出真正来到调用点的输入。`--queue value-schema` 复核每个到达位置的结构、分支表、证据位置和摘要后才会暂缓。若没有任何输入到达，仍然保留。

## 边界

* JavaScript、TypeScript、TSX、ArkTS、Python 使用直接字面量。Java 需要 `layout: java-collections`，Go 需要 `layout: go-composite`，规则同[集合分析](ink_layout.md)。
* `booleanInputs` 从零开始，按升序列出入口参数位置，最多四个。空列表可用于只追踪直接调用。输入按假在前、真在后的笛卡尔积编号。不同输入隔离对象状态，同一输入内按调用顺序保留别名、参数改写、返回对象及提前退出。相同结构证据只存一份。
* 只解析显式提供的文件。复用直接调用索引。支持可唯一定位的辅助函数和部分跨文件引用。依赖普通调用、内建容器、闭合代码和无隐藏副作用的假设。遇到动态目标、不可解析调用、循环、递归、未提供的输入或超出预算，保留未知。
* 调用深度至多六层，每个选点最多 96 次辅助调用、8,192 次源码操作。条件和证据均有界。不枚举整个仓库的输入，未启用 `flow` 时保持原有路径。

## [预登记对照](ink_route_plan.md)

24 张手工路径表展开为七种语法的 168 个预选位置。原校准和留出两组各有 70 个常规位置和 14 个保护位置。开启前常规位置均未知。开启后每个常规位置均核对了四个输入的到达与违反条件情况。两个分组的误留分别从 35、28 到 0，漏留与错误答复皆为 0。28 个未知保持。队列 168 → 105。两端的报告摘要和逐题结果一致。

一次逐条创建独立报告并做队列选择，Linux 约 92 → 253 ms，Windows 约 218 → 565 ms。这里排除了定位，上述数字不能当作批量复用索引时的吞吐。没有增加 CWE 计数。
