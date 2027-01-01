# 固定整数数组、引用和传值

`object_sharing` 自动处理普通 Rust 函数的固定整数数组。Go 函数以固定数组短声明开头时使用同一套存储模型。Go 切片字面量仍走原来的共享分析。支持指定局部变量 `origin`，也可以用 `originArgument` 来比较两个交付值。

```python
from jstring import Inspector, Request

source = b"fn draw(){ let mut a=[1,2]; let mut b=a; emit(&mut a,&mut b); }"
call = b"emit(&mut a,&mut b)"
start = source.index(call)
options = dict(selection="argument", originArgument=0, argument=1)
request = Request("paint.rs",start,start+len(call),"object_sharing",options)
decision = Inspector({"paint.rs":source}).decide(request)
print(decision.answer["facts"]["object_sharing"]["relation"])  # separate
```

- [Go 数组](https://go.dev/doc/effective_go#arrays)传值时复制元素。`&a`、普通指针局部和 `a[:]` 则保留底层数组。固定数组重新赋值保留目标存储。指针改绑只影响其后的使用。
- 这里的 [Rust 整数数组](https://doc.rust-lang.org/std/primitive.array.html)元素可复制。显式 [共享借用与可变借用](https://doc.rust-lang.org/reference/expressions/operator-expr.html#borrow-operators)保留来源。共享对象不表示接收方有写权限。无法证明的借用冲突会保留未知。
- `delivery` 标明交付方式。队列重放匿名绑定、借用和复制记录后才可暂缓。Go 返回支持固定整数数组或其指针，Rust 支持显式返回 `[i32; N]` 的值。Go 的返回范围不含分号，Rust 可选完整语句或其中的返回表达式。
- 限于无参普通函数和直线前缀，假设程序类型正确并按通常方式到达该位置。未分析任意生命周期、非整数元素、部分切片、并发或隐式外部变更。复制也计入 64 个存储对象和 128 个元素的预算。判断的是传入时的存储关系。

## 教学练习

[预先登记](fixed_handoff_plan.md)后在 Linux 和 Windows 上各验证 20 张卡、两种语法。两个划分分别有 16 例准确和 4 例未知，跨平台评分一致。44 处原始命中中，16 处存储独立暂缓，16 处共享、8 处未知和 4 处未标注均保留。只为 Rust 补充 [CWE-374](https://cwe.mitre.org/data/definitions/374.html) 的条件事实。Go 作为既有切片能力的补充练习。[规则](results/fixed_handoff/positions.yml)和[校验记录](results/fixed_handoff/checks.json)可复核。
