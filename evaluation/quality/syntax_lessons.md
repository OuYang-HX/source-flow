# Java 课堂方法登记

[登记表](results/syntax_lessons/registration.json)按脚本 GROUPS 固定的 21 个编号覆盖 SARD #111 清单 751 个用例。按整个编号判定，18 组 395 例符合条件，共 395 个正入口、668 个负入口、834 个无标签方法。另 3 组 356 例全部保留，其中 13 个跨文件。未纳入组的局部标签仅供审计，不进入分母。reasons 按用例计，同一用例可有多项原因。

仅解析声明。清单编号从 1 起，files 按清单顺序，方法以文件序号和从 0 起的半开字节区间定位。行号从 1 起，含首尾。保留重复标注。沿用 scenarios 的文件变体、家族与教学入口分组。每例须单文件、变体可识别、语法树无错误、唯一顶层类，方法须直属该类、有方法体、名称唯一。只认单成员且与声明位置相符的 bad 和 good1 至 good5，须有唯一正入口及至少一个编号负入口。其他分组入口、多成员或歧义均使整组不适用。其余方法记 null，构造器不计。清单须至少有一条标注且所有标注在唯一正入口内。无标注不推断负标签。家族字段沿用文件名模板，空字符串可能表示无子模板。同源变体与同例入口相关，不能视作独立抽样。标签仅描述教学约定，不判断程序行为。

在项目根设置 JULIET_JAVA_ZIP 后，register(Path) 返回登记对象，verify(Path) 重新生成并逐字节核对，差异抛出 ValueError。默认单测不读取 ZIP。

```sh
python -B -m evaluation.quality.syntax_lessons --verify
python -B -m unittest discover -s tests -p test_syntax_lessons.py
```
