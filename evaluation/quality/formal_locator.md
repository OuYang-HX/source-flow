# 绘画函数形参定位

从 evaluation.quality.formal_locator 导入 locate。传入 ast-grep 0.51.4 可执行文件绝对路径、语言名、标签到 UTF-8 源码（str 或 bytes）的映射。语言名忽略大小写，支持 Java、JavaScript (JS)、TypeScript (TS)、TSX、ArkTS、Python、Go、C、C++ (cpp)、Rust。ArkTS 需要 evaluation.cwe.grammars.arguments 及 CWE_GRAMMARS 下已固定摘要的 arkts.tgz。

每个非空批次启动一次 scan。每个输入单独写入临时目录，文件名由内部序号和语言扩展名生成。原标签仅用于内存映射。返回每个标签对应的列表，元素为 {"start": 起点, "end": 终点}，按原始 UTF-8 字节半开区间排序去重，无匹配返回空列表。扫描失败抛出异常。

规则从 identifier 逐层检查直接父节点和对应字段。限定普通顶层函数，Java 限方法。支持部分默认值、类型注解及简单指针或引用。导出或装饰包装、嵌套函数、箭头函数、生成器、解构、复杂声明符、可变参数等可能遗漏。语法错误恢复可能产生误报。结果只说明语法位置，不代表绑定关系。源码仅交给解析器。

集成后设置 SG 为可执行文件绝对路径并从包根运行
`python -m unittest discover -s tests -p test_formal_locator.py`。
