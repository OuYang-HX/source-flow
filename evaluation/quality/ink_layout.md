# 追踪集合的构造、写入和别名

`value_schema` 在原先五种[直接字面量](ink_shape.md)之外增加六种语法的显式构造约定。继续用整个调用的区间。普通检视不会默认启动该分析。

```java
var dots = new java.util.ArrayList<Object>();
var page = new java.util.HashMap<String,Object>();
dots.add(4);
page.put("x", dots);
var copy = dots;
copy.set(0, 6);
draw(page);
```

在 `draw(page)` 查询 `{"index":0,"layout":"java-collections","schema":{"const":{"x":[6]}}}`。
对象存进去后，原列表和 `copy` 仍指向同一个列表。通过别名改动元素会反映到 `page`。
如果重新给 `copy` 赋一个新列表，旧列表保持原样。位置、布局、绑定数、写入数与结构一起进入证据。
可以用 `--queue value-schema --format context` 只看不符或未知的位置。

| layout | 语言 | 条件 |
| --- | --- | --- |
| `java-collections` | Java | 标准可变字符串键 Map、ArrayList、普通 get、put、add、set、clear、局部重绑定。也认识 [Map.of](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/Map.html)、[List.of](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/List.html) 和单元素工厂，拒绝无法确认的写入。 |
| `go-composite` | Go | [复合字面量](https://go.dev/ref/spec#Composite_literals)中的 `map[string]any`、`[]any` 以及 interface{} 等价形式。支持本地别名、读写索引、普通重绑定。append 等可能分配新底层数组的操作暂留。 |
| `sqlite-json` | SQL | 假设采用 [SQLite JSON 函数](https://www.sqlite.org/json1.html)，检查直接 json_object、json_array 等生成的逻辑 JSON 数据。嵌套的普通字符串仍是字符串。保留重复键、未知列和未支持的 JSON 转换。 |
| `counted` | C、C++ | 显式声明的纯值构造函数。对象首参数为键值对数量，数组首参数为元素数量。 |
| `pairs` | Rust | 显式声明的纯值构造函数。对象接收键值对数组，列表接收值数组。 |

最后两种需要额外给出函数名，例如
`"constructors":{"object":"record","array":"series","integer":"whole","string":"text","boolean":"flag","null":"blank"}`。
这些名字由调用方决定。值应可复制。函数名重复、计数不符、动态参数或未知调用会阻止暂缓。这里没有推断第三方 API、宏或运行时类型。

只观察当前块最多 128 条先行语句和 64 KiB 的局部历史。对象投影与嵌套展开继续受节点和深度预算约束，循环引用、超限、无法排除副作用均留在队列。依赖标准类名及内建函数未被替代等假设，未执行编译器类型检查。

## 迁移验证

[预登记](ink_layout_plan.md)沿用了六个问题的 60 张卡。六种语法的 360 个目标位置均命中。原分组各 144 个常规结论正确，另各 36 个未知保持。合计误留 144 → 0、漏留 0。SQL 内联后 60 个位置只有 58 个不同输入，重复的都是保护题。C、C++ 和 Rust 的 180 个位置依赖显式构造契约。未将这些搬运题当成新的独立数据集。

按全部宽规则命中计算，1,231 个位置中还有 871 个未标注的辅助调用，全部保留。因此总量 1,231 → 1,087，减少 11.7%。目标位置的逐项上下文含空页 232,293 → 207,105 字节。Linux 一次采集定位 123 ms、求解 136 ms、队列分页 33 ms。Windows 重新跑定位和求解，核对了全部按语法、问题、分组的统计。两端结果一致。补充 36 个原空白条件单元。这里检验的是输入形态，无法据此判定真实产品如何处理它们。
