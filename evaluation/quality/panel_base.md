# 跨文件的 Java 父类和字段声明

对整条 `class_declaration` 使用 `--match --facts class_hierarchy --queue class-hierarchy`。
在同一源码快照中提供相关顶层类。工具不下载依赖，也不加载类。

| 契约 | 保留的确定情形 |
| --- | --- |
| `{"model":"ancestry","base":"art.PanelBase"}` | 从所选类的直接父类开始，已知的继承链上没有指定类 |
| `{"model":"privateFields","base":"art.PanelBase"}` | 已确认属于指定类的严格子类，且自身至少一个字段不是 private |

第二项包括 static 以及同一声明中的多个名字。父类字段和局部变量不计入。无法确认子类关系时，字段问题保留未知。
类型可以是显式限定名、单一导入或同包名。支持的子集依据 [Java 名字解析](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.4.1)、[单一导入](https://docs.oracle.com/javase/specs/jls/se21/html/jls-7.html#jls-7.5.1) 和 [类继承](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.1.4)。

同一检视快照按需建立一次顶层声明表。随后只追所选类的父链，字段问题只读取当前类成员。证据给出沿途声明位置和各步的解析方式。每轮最多 4,096 个 Java 文件、64 MiB Java 源码和 64 条父边。缺少类源码、重复声明、不可访问的父类、继承环、通配符导入、泛型或预算超限会保留未知。隐式 Object 不参与计数。调用方应声明所需基类和受约束的角色。

## [冻结结果](panel_base_plan.md)

[通用类选择器](results/panel_base/positions.yml)匹配 88 处。32 个指定位置中，12 个确定违反、12 个确定符合、8 个未知。两个问题在两区各有 3 个阳性、3 个阴性、2 个保护样例，无误留、漏留和保护丢失。指定位置从 32 降到 20。另有 56 个未标注的位置全部保留，整批从 88 降到 76，减少 13.6%。

[Linux 记录](results/panel_base/checks.json)复用已核对的坐标，32 份独立报告共约 16 ms。Windows 独立定位约 312 ms，求解约 73 ms。双端分项计分摘要相同。另有 [16 个跨包检查](../../tests/panel_packages.py)，不计入覆盖数量。

CWE-104 与 CWE-608 使用给定角色和基类关系的教学条件。[分层证据](results/panel_base/layer.json)没有验证任何具体框架的配置、运行时绑定或业务后果。
