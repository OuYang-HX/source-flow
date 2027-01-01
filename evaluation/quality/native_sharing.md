# C 和 C++ 的数组共享

`object_sharing` 在调用实参或返回处核对存储。以下仅分析一个绘图练习的源码文本。

```python
from jstring import Inspector, Request

src = b"""void draw(void) {
    int base[2]={1,2};
    int other[2]={1,2};
    int *p=base;
    int *saved=p;
    p=other;
    emit(saved,p);
}"""
call = b"emit(saved,p)"
a = src.index(call)
view = Inspector({"draw.cpp":src})
for i in range(2):
    options = dict(origin="base", selection="argument", argument=i)
    query = Request("draw.cpp",a,a+len(call),"object_sharing",options)
    print(view.decide(query).answer["facts"]["object_sharing"]["relation"])
```

第一个结果为 `same`，第二个为 `separate`。保存地址之后再给 `p` 赋值，不会同时更改 `saved`。两个数组内容相同也可能来自不同声明。`&p[1]` 保留底层对象和偏移，共享只表示同一数组。位置选择整个调用。使用 `selection="return"` 时选择包含分号的整条返回语句，并去掉 `argument`。

适用范围为无参普通函数中的整数数组、显式长度、简单指针声明和改绑、常量有效下标以及纯整数写入。返回的指针须能追溯到静态存储。存在宏、未知前置调用、条件更新、无法证实的地址运算或形参来源时保留未知。最多 128 个前缀语句、64 个数组、每个 64 格、合计 128 格。匿名 `storageTrace` 记录绑定、来源、偏移及位置。`object-sharing` 队列重放这些步骤后才接受分离结论。公开结果不包含数组内容。

## 固定练习

[预先登记](native_sharing_plan.md)的 20 张卡分别生成调用和返回两种观察，覆盖 C 和 C++，共 80 例。Linux、Windows 评分相同。每个划分含 32 个可判实例和 8 个保护项，两组可判实例都与标签一致，保护项全数未知留队。88 处原始命中中，32 处同一数组留队、32 处分离暂缓、16 处未知留队，另有 8 处无标签命中留队，合计保留 56 处。见 [规则](results/native_sharing/positions.yml)、[校验记录](results/native_sharing/checks.json)和[分语法结果](results/native_sharing/layer.json)。

[CWE-374](https://cwe.mitre.org/data/definitions/374.html) 与 [CWE-375](https://cwe.mitre.org/data/definitions/375.html) 仅增补四个语言格的条件事实。结论依赖边界需要独立副本这一前提，接收方是否可信仍需另行判断。
