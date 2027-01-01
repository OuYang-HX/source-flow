# 助手写入是否改变调用者的序列边界

```python
from jstring import Inspector, Request

source = """def shade(p, i, tone):
    p[i] = tone

def draw():
    a = [2, 5, 8, 0]
    shade(a, 1, 0)
    return a[0]
"""
offset = source.encode().rindex(b"a[0]")
options = dict(model="counted", start=1, marker=0, countIndex=0, helpers="locals")
q = Request("strip.py",offset,offset+4,"sequence_boundary",options)
f = Inspector({"strip.py":source}).decide(q).answer["facts"]["sequence_boundary"]
assert f["relation"] == "early" and len(f["calls"]) == 1
```

[序列边界](sequence_boundary.md) 的 `helpers="locals"` 选项打开同文件命名助手。由调用方绑定实际参数，按执行次序将写入映射到对应存储。相同对象传给多个形参时，后续读能看到前面的写。函数名、数组值和整数文本不加入调用证据。`calls` 按进入次序给出调用位置、声明、深度和实参传递方式。

- 普通 Java 静态方法、Python 函数、JavaScript、TypeScript、TSX 和 ArkTS 函数中的数组共享元素。C 与 C++ 限直接 int 数组和 int 指针传参。Go 区分切片与定长数组。Rust 区分 i32 定长数组的值复制与显式可变借用。
- 只接受唯一、直接、无返回值的助手。形参来自本地数组、十进制整数或已绑定形参。助手体只包含单格赋值和同类调用。未知操作、重载、递归、引用不明或越界时不作结论。最多 8 层、32 次辅助调用，原有序列存储和操作上限继续适用。调用方需保证普通同步执行、无外部替换或隐式写入。

## [变形回归登记](sequence_helpers_plan.md) · [定位和回答](results/sequence_helpers/)

沿用 40 个已知最终序列，改写为 10 种语法的 400 个实例。直接调用和多层参数交换分别 160 个常规判断与原标签一致、40 个保护项未知。双端均保留 160 个满足问题条件的点、80 个未知点和 760 个无标签点。未增加独立题数或 CWE 编号。
