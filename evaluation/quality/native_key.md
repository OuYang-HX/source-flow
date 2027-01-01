# 追踪复制后交给助手的画板句柄

[映射键写入](key_write.md)的同一种问题也适用于声明了句柄语义的 C、C++ 和 Rust 课堂接口。以 Rust 为例，选中 `show(x)`，使用 `--match --facts object_contract --queue object-contract`。

```rust
fn send(m: i32, key: &str) { stamp(m, key); }
fn paint(a: &str, p: bool) {
    let x = fresh();
    let y = fresh();
    let mut z = x;
    if p { z = y; }
    send(z, a);
    stamp(x, "rim");
    show(x);
}
```

```json
{"model":"write-keys","index":0,"allowedKeys":["rim"],
 "keyInputs":[{"index":0,"values":["rim","edge"]}],
 "flow":{"helpers":"direct","booleanInputs":[1]},
 "handles":{"create":"fresh","write":"stamp"}}
```

当 `p` 为假时，`z` 和 `x` 指向同一张画板。首笔可以写到 `edge`，末笔的固定写入不会覆盖这项历史证据。`p` 为真时只需记录 `x` 上的固定写入。若两种路径都只写另一张画板，观察点可以从这一类问题的队列中移出。

- 调用方声明两个不同的外部操作。无参数创建每次成功返回新身份，复制保持身份。写入只把第二个位置的文本作为第一个位置的键。标量形参按值传递。假定没有其他效果、隐式别名、异常退出、失效或转码。限 C 和 C++ 的 `int`、`const char *` 及布尔值，Rust 的 `i32`、`&str` 和 `bool`。C 系列键限不含空字符的 ASCII。
- 解析同一文件内的普通直接函数。拒绝同名定义、无法解析的写入、整数冒充句柄、指针运算和递归。沿用总计 32 个组合、6 层助手、96 次调用、8192 步及 512 次写入的预算。证据中的 `storage` 必须为 `handles`。不推断底层存储、所有权或权限。

## [冻结的对照](native_key_plan.md)

复用 48 道逻辑题，每种语法各一份。每个角色的校准与留出各 36 个，分别为 15 个保留、15 个排除和 6 个未知保护。Linux 与 Windows 的评分及证据一致。120 个常规项及其历史全部与独立解释相符，24 个未知全部保留。选点 144 → 84，另有 1176 个未标注调用全留，宽规则 1320 → 1260。选点的非空上下文 101994 → 67454 字节。

Linux 复用定位，复核与入队分别约 226、13 ms。Windows 独立定位约 1490 ms，复核与入队约 502、42 ms。仅反映本轮[给定角色下的条件证据](results/native_key/layer.json)。
