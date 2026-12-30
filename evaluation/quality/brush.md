# Java 有限输入断言的整数语义

0.49 在 [`finite_assertions`](branches.md) 的显式请求里增加了三项选择。适合规则已定位到断言、默认查询仍缺信息的情况。输入是文件快照、完整 `assert` 语句的 UTF-8 半开字节区间和选项。无需构建或执行目标项目。

```python
from jstring import Inspector, Request

src = b"""class Paper {
    final int stride = 3;
    void draw(boolean blue) {
        int i = 0;
        do {
            ++i;
            assert blue || i % this.stride != 0;
        } while (i < 4);
    }
}"""
start = src.index(b"assert ")
where = "Paper.java", start, src.index(b";", start) + 1
options = {"members": "declared", "loops": "structured", "integers": "java32"}
inspector = Inspector({"Paper.java": src})
old, new = inspector.decide_many([Request(*where, "finite_assertions"),
                                 Request(*where, "finite_assertions", options)])
assert old.reason.value == "unsupported" and new.reason.value == "solved"
fact = new.answer["facts"]["finite_assertions"]
assert fact["enabled"]["verdict"] == "always-pass"
assert fact["enabled"]["failureRows"] == [0]
assert fact["enabled"]["laterFailureWitness"]["visit"] == 3
assert fact["disabled"]["visitCounts"] == [4, 4]
```

第一次访问都通过。`blue=false` 在第三次访问失败。只读首次判定会把它错排出队。处理重复访问要看 `anyVisitFails`、`failureRows` 和见证路径。未定位、未决或超额都不代表通过。

## 开关与边界

- `members` 可取 `private` 或 `declared`。前者保留私有常量和私有静态短函数的原口径。后者允许同一顶层类中可核定的 `final` 标量常量、完整初始化实例上的直接读取以及静态单返回助手。核对所有引用、声明先后、实参类型和循环依赖。继承分派、其他类的字段、可变状态与未建模副作用保持未决。见 [JLS 常量变量](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.12.4)和[常量表达式](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.29)。
- `loops` 可取 `basic` 或 `structured`。后者增加 `do … while` 和无标签 `continue`，包括穿过传统 `switch` 继续最近一层循环的路径。`for` 的更新在下一次条件之前执行。见 [JLS do](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.13) 与 [continue](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.16)。
- 以上两项同时提供。可选的 `integers` 只接受 `java32`，保留 Java `int` 的有符号 32 位结果。含二、八、十、十六进制字面量，算术、位运算、移位、布尔非短路运算与相应复合写入。负数除法向零截断，余数符号跟随被除数，移位仅取距离低五位。见 [JLS 除法](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17.2)、[余数](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17.3)、[移位](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.19)。`long`、混合宽度、强制转换和一般对象不作推断。未传选项的默认结果保持原样。

仅针对满足声明类型的 Java。先核对整段形状，再沿实际路径求值。短路右侧未访问时不求值，非短路布尔操作需要两侧。实际遇到除零、无法确认接收者或缺少定义时，整题返回 `unsupported`。单个整数字面量最多 128 字节，方法至多 8 个布尔形参、64 个局部槽，每层循环最多 8 次，每次遍历最多 512 步，表达式深度上限 24，共享工作预算最多 32,768。超额返回 `exhausted`。两种情况均不发布部分真值表。意外编程错误继续向上抛出。

## 两轮分别登记

先封存[成员与循环](https://github.com/OuYang-HX/source-flow/commit/3aa77a83377b36c046b13c8901441b06ef47e3c0)和[计分方案](brush_plan.md)，再导入[第一组](https://github.com/OuYang-HX/source-flow/commit/708311248d109163d50bbb4c16ab29790727c48f)。第一轮对这组没有增益，160 道均未解出。确认缺少通用整数语义后保留原始答卷，另行封存[第二轮实现](https://github.com/OuYang-HX/source-flow/commit/8567adee3f2460ed2f47656de205a087349a744a)和[复核方案](ink_plan.md)，再导入[第二组](https://github.com/OuYang-HX/source-flow/commit/501a1a6422757110f63d963d3fb203dd304e8c89)。第二轮把第一组当作已见校准材料。所有题只使用原有 [Java 定位规则](assertions/java.yml)，逐位置核对默认、批量、逆序与单次调用。

| 课堂材料 | 普通题 | 两种模式下正确的输入行 | 未决普通题 | 错答 | 保护题拒答 | 待审 | TP / FP / TN / FN |
|---|---:|---:|---:|---:|---:|---:|---|
| 第一组，默认及第一轮 | 160 | 0 / 1,200 | 160 | 0 | 4 / 4 | 160 | 64 / 96 / 0 / 0 |
| 第一组，第二轮校准 | 160 | 1,200 / 1,200 | 0 | 0 | 4 / 4 | 64 | 64 / 0 / 96 / 0 |
| 第二组，默认 | 192 | 0 / 1,440 | 192 | 0 | 6 / 6 | 192 | 106 / 86 / 0 / 0 |
| 第二组，第二轮留出 | 192 | 1,440 / 1,440 | 0 | 0 | 6 / 6 | 106 | 106 / 0 / 86 / 0 |

第一、二组分别定位了 244、246 个断言，包含全部 164、198 个登记点。逐行核对首次到达、访问次数及任一次失败。额外断言按位置保留，不能算作有独立标签的题。正例是启用模式存在至少一个失败输入。全部保留未知项。两个课堂组均未观察到退步，题目由有限模板生成，不能外推到其他 Java 项目。

**历史公开组结果没有改善。** [SARD 111](branches.md) 的 98 个位置仍是 14 个可排除、14 个需保留、70 个未决。24 个外类字段、18 个常量作用域、14 个局部声明、14 个控制流问题仍然存在。94 个有标签的方法中有 66 个含未决位置。单纯定位送审 94 个，旧版与两轮显式查询均送审 80 个，其中 TP 34、FP 46、TN 14、FN 0。尚无额外的公开集降噪证据。CWE 目录、原有标签与规则均不变。

## 时间与复核

每台设备、每组 24 对。表内为整组毫秒中位数，含保护项。首次包含新建 `Inspector` 和一个决策，复查在同一实例上完成。只计算查询，排除定位、I/O、构造请求和序列化。A 是首轮，B 是第二轮。比值以每对为单位计算，因而与两个中位数直接相除略有差异。

| 对比 | 设备 | 首次默认 → 显式 | 首次 P95 默认 → 显式 | 复查默认 → 显式 | 首次成对比值中位数 |
|---|---|---:|---:|---:|---:|
| A · 第一组 164 | Linux A | 82.588 → 82.478 | 91.46 → 90.466 | 4.078 → 4.208 | 1.0061 |
| A · SARD 98 | Linux A | 28.149 → 27.831 | 33.296 → 33.33 | 2.348 → 2.41 | 1.0042 |
| A · 第一组 164 | Linux B | 140.257 → 141.237 | 150.761 → 149.105 | 7.289 → 7.48 | 1.0053 |
| A · SARD 98 | Linux B | 49.325 → 49.33 | 52.867 → 53.631 | 4.272 → 4.36 | 1.0084 |
| A · 第一组 164 | Windows | 142.616 → 143.333 | 147.749 → 147.184 | 6.395 → 6.55 | 1.0014 |
| A · SARD 98 | Windows | 48.38 → 48.25 | 51.42 → 49.156 | 3.853 → 3.889 | 0.9965 |
| B · 第一组 164 | Linux A | 82.026 → 321.385 | 93.841 → 333.212 | 4.129 → 7.123 | 3.8958 |
| B · 第二组 198 | Linux A | 64.881 → 218.092 | 75.433 → 236.71 | 4.639 → 6.763 | 3.387 |
| B · SARD 98 | Linux A | 29.447 → 29.703 | 31.205 → 32.136 | 2.439 → 2.511 | 1.0233 |
| B · 第一组 164 | Linux B | 141.322 → 610.439 | 151.088 → 624.268 | 7.275 → 11.115 | 4.3199 |
| B · 第二组 198 | Linux B | 111.333 → 414.761 | 119.177 → 428.118 | 8.489 → 11.172 | 3.7409 |
| B · SARD 98 | Linux B | 49.002 → 49.499 | 51.815 → 49.973 | 4.256 → 4.348 | 1.0088 |
| B · 第一组 164 | Windows | 142.845 → 531.116 | 176.971 → 550.329 | 6.452 → 10.085 | 3.7152 |
| B · 第二组 198 | Windows | 107.69 → 347.558 | 113.017 → 349.88 | 7.073 → 9.708 | 3.2132 |
| B · SARD 98 | Windows | 48.462 → 49.32 | 52.966 → 50.33 | 3.835 → 3.947 | 1.0166 |

第二轮独立题从快速拒答变为枚举，首次耗时增加至约 3.2–3.8 倍。公开组首次增加约 0.9%–2.3%，没有带来额外收益。不建议对所有命中无条件打开。另测 Linux A 上一个 Python 文件中 100 个函数只改 1 个的默认 `state` 检视，192 对输出一致，中位数 19.293 → 19.427 ms，P95 24.248 → 24.057 ms。没有据此估算全仓吞吐。

[原始证据](results/brush/)含逐题判定、保护、未决类别、两轮全量答卷、各设备原始测量和 `state` PR 记录。[离线重算](brush_study.py)只需项目本身和已有解析依赖。

```sh
python -B -m unittest tests.test_brush_release
```

按原 [SARD 归档和工具版本](branches.md)另配 `AST_GREP` 和 `JULIET_JAVA_ZIP` 后，可用以下命令重新定位并核对源码。无需 Java 运行时。

```python
from pathlib import Path
import os
from evaluation.quality import brush_study

brush_study.observations(binary=Path(os.environ["AST_GREP"]),
                         archive=Path(os.environ["JULIET_JAVA_ZIP"]))
```
