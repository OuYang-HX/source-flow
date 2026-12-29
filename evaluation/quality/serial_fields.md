# Java 默认序列化字段图的独立教学对照

## 问题

[CWE-1070](https://cwe.mitre.org/data/definitions/1070.html) 描述可序列化数据元素包含不可序列化成员。
依照 [Java SE 21 对象序列化规范第 1.5 节](https://docs.oracle.com/en/java/javase/21/docs/specs/serialization/serial-arch.html#defining-serializable-fields-for-a-class)，
默认字段排除 `static` 和 `transient`，另有自定义字段和序列化钩子。
[Serializable](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/io/Serializable.html)
涉及对象图，[String](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/String.html)
具有这个标记。这里仅验证一个源码类型图问题。选定顶层终类的声明名后，沿默认字段能否到达
已知不带该标记的类。不能据此推断其他对象、运行时行为或安全结论。

仅单个无包声明的 Java 教学单元，限定普通初始化和默认字段，所有类均为顶层终类，
无显式父类、方法、嵌套类或构造器。只接收全限定标记或唯一的显式导入。
只接受 `final` 简单字段、受限直接标量和同文件相同类型的无参直接创建。
忽略字段不作为到达边，但初始化关系仍须无环。拒绝歧义、未知类型、可变字段、自定义方案、
不完整位置和超预算输入。上限为 16 KiB、4096 个语法节点、32 个类、每类 16 个字段、共 128 个字段。
只作静态语法与绑定分析，不编译、不加载或执行 Java，不做任何序列化或反序列化。

## 预登记和分母

[清单程序](serial_fields.py)在实现前冻结 170 份手写生成的源码、174 项互异查询。
根类 R 带标记，H、L、W 三类是否带标记用 h、l、w 表示。
四条边 R→H、R→L、H→L、H→W 是否作为默认字段用 a、b、c、d 表示。
枚举 7 个布尔量的全部 128 种组合。非默认边被声明为静态或暂态字段。
真值由独立闭式公式给出，不从语法树或分析器计算。

- H、L、W 分别在 `a`、`b ∨ (a ∧ h ∧ c)`、`a ∧ h ∧ d` 成立时到达。
- 任一可达类未带标记即为 `nonserializable-member`，共 65 项。
  其余 63 项为 `supported-members`。不沿已知不带标记的类继续计算。
- 另有字段或钩子 20 项，绑定 18 项，选点 5 项，预算 3 项，共 46 项控制。

名字、顺序和拼写由固定摘要置换。按源码次序独立标记 280 个类、524 个字段和
320 个字段目标。每个位置核对文件、一基行号及 UTF-8 半开字节范围。
`target` 表明声明位置，静态和暂态引用的目标不一定在到达子图中。
判定和完整证据须同时相同。未知无部分证据，缺少精确节点单列，错序或漏答拒绝评分。

清单与评分程序先于实现锁定，禁止按题名、标签、计分或具体位置修改判定。
实现时只检查另写的语法小例。查询只接收无标签输入，封存回答后再评分。
作者知道生成规则，分离的是输入、标签和查询过程，不能视作第三方独立样本。

| 对象 | SHA-256 |
|---|---|
| 输入 | `d44f1252a4c26cd08e0f37ac5d1e1eb1ba5be512dac40d5f56cf9921934761e8` |
| 标签 | `ecc767e5de131bbe71cb6e5493d18cd1dccee7d63e6de0d9d40fe521e2e0a70e` |
| 分母摘要 | `8ba6c541ec1c2ee1f0f819e2708cf24e9fd8f6789b226bbdd023ebe6457c2970` |
| 评测程序 | `a36b42087456337fda4d517846fa854e16cc86f91d266089639d453e85d04236` |

在项目根目录执行，输出使用全新目录。

~~~sh
out="$(mktemp -d)"
python -B -m evaluation.quality.serial_fields freeze --inputs "$out/inputs.json" \
  --labels "$out/labels.json" > "$out/summary.json"
python -B -m evaluation.quality.serial_fields predict --inputs "$out/inputs.json" \
  --predictions "$out/answers.json"
python -B -m evaluation.quality.serial_fields score --labels "$out/labels.json" \
  --predictions "$out/answers.json" --out "$out/score.json"
python -B -m unittest -q tests.test_serial_fields
~~~

## 首次封存结果

[实现](../../jstring/serial_fields.py)只在调用 `describe(flow, file, node, unit)` 时读取现有语法树。
先按声明绑定类型和字段，在所有创建关系上排除环，再单独遍历已知默认字段。
被多个字段引用的类只记录一次。证据按源码排列，类记录之后是该类的字段。
未带标记的成员类型作为终点。类名、字段名和字面量内容不出现在事实中。
限定直接的 `int` 小十进制数、布尔、简单字符串和直接创建的同类型成员。
图遍历按类及字段总数线性增长，超预算或不在声明子集内时不给部分结论。

Linux、Python 3.13.18、Tree-sitter 0.25.2、Java 语法包 0.23.5。
先用另写的声明小例做接口核对，再对冻结输入生成并封存所有回答，最后单独加载标签。
没有根据首次结果修改实现、输入、分母或评分。

| 分组 | 查询 | 与完整标签相同 | 有原因的未知 | 无精确节点 |
|---|---:|---:|---:|---:|
| 可达未带标记成员 | 65 | 65 | 0 | 0 |
| 默认字段闭包受支持 | 63 | 63 | 0 | 0 |
| 字段或钩子 | 20 | 0 | 20 | 0 |
| 绑定 | 18 | 0 | 18 | 0 |
| 选点 | 5 | 0 | 4 | 1 |
| 预算 | 3 | 0 | 3 | 0 |

选中标识符局部字节时没有对应节点，保留原分母，不能计作成功拒绝。
174 次查询循环首次耗时 112.15 毫秒，独立重放 113.15 毫秒，含建快照、首次导入和可编码性检查。
两次回答逐字节相同。[8 项单测](../../tests/test_serial_fields.py)均通过。

| 封存对象 | SHA-256 |
|---|---|
| 首版登记页 | `e0a7a57b15c2ad448aa5e4fc068ea59f385321fb6c92f0c38ba6e03b20cd38ec` |
| 模块 | `eaed43b5d554b7d36320875f3d697c43baa3fcd8ef25ea8bed6e2dc3738e00a3` |
| 单测 | `d79c534b6184a4f769d1cd1708026c3710e7fde1641b586e91f37d452f4c903a` |
| 逐项回答 | `83fec11992dcd16f76d1f022d2f31f4cda58d169e796016fa1d8827437555420` |
| 逐项评分 | `c2efde9f0edf1db8f2e9ebaf19d6cfcf53334f02194ec1392fa3bfd183970452` |
