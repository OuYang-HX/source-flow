# 绘图标量练习

每题是一段供解析的 C++ 片段。单个入口函数 plot 接收两个按值传入的 int，没有显式调用者。mark 和 shade 故意省去声明。只追溯 mark 唯一实参在求值时的来源，无需编译或运行片段。

普通 int 初始化复制当时的值。引用绑定保留同一对象的身份。假定 shade 可能通过引用修改任意实参所指的对象，作用只限于本次调用期间传入的对象。已经独立保存的副本不受原对象后续修改影响。若这种修改可能影响所选值，归入 protection，标为 unknown，leaves 为 None。

其余题归入 regular。沿每个运算分支回溯到数字原文和入口形参声明中的名字。保留所有语法成分，即使代数化简可以抵消。只有数字时标为 literal-only，含入口形参时标为 parameter-component。相同位置只记一次，不同位置的同值数字分别保留。start、end 与每对叶子坐标均以源文件开头为零点，使用 UTF-8 字节半开区间。叶子按位置升序排列。

calibration 和 heldout 各有三个互不重合的结构族，每族三种标签各两题。每区 18 题，共 36 题，其中 regular 24 题，protection 12 题。

cases() 按 id 排序并重新构造记录。registration() 返回 count 及两份 SHA-256 十六进制摘要。inputs_sha256 包含 id、language、file、source、start、end、split、family，labels_sha256 包含 id、group、expected、leaves。两份均按原顺序投影为 JSON 数组，对象按键名排序，使用紧凑分隔符、UTF-8 编码且末尾无换行。
