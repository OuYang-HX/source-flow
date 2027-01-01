# 画室记号放在哪里

老师把需要保护的画室记号写在 Java 的一个 int 字段中。每张题卡选中一条完整字段声明。即使同一类内还有别的字段，也只看选中项及其直接所在的类。

| 题组 | 判定问题 | 符合示例 | 不符合示例 |
| --- | --- | --- | --- |
| package | 字段是否省略了显式访问修饰符，采用包访问权限？ | `final int charcoal = 2;` | `private int canvas;` |
| open | 字段是否声明为 public？ | `public final int banner = 1;` | `private int print = 3;` |
| variable | 字段是否同时满足 public 且没有 final？ | `public int line = 2;` | `public final int dot = 7;` |
| inner | 字段是否直接声明在非 static 的成员内部类中？ | Scene 内的 `class Panel` | 顶层 Scene 或 Scene 内的 `static class Panel` |

符合题目条件记 present，不符合记 absent。access 记录字段的访问权限，final 记录字段有无 final，nested 区分顶层类 top、成员内部类 inner 和静态嵌套类 static。类上的 static 与字段上的 final 分开判断。

练习限定为单变量声明和简单命名类。多变量声明、泛型宿主、显式继承和带注解的声明作为保护题，记 unknown，三个属性留为 None。每组校准和留出各六张，共 48 张。

`[start, end)` 按 UTF-8 字节选中完整声明，从第一个修饰符、注解或类型开始，包含初始化式和末尾分号，排除行首缩进与换行。
