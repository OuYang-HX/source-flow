# 布尔和小数值条件的独立留出

[预言机](primitive_oracle.py)按语言生成独立的小型展示函数，只请求最后一个完整判断条件。每个闭合问题恰有一个原始布尔形参，分别枚举假、真。输入、位置、控制类型、逐点真假和提前退出数的清单 SHA-256 为 `c882a2ec69ad915f0ee94b1acaf28723957872c0921879db392cdc504cdfe94b`。首次引擎回放前固定代码、协议与[测试](../../tests/test_quality_primitive_oracle.py)。不编译、执行或导入这些函数。

## 语义与分母

共 21 组 484 个精确语法位置。JavaScript 116、TypeScript 105、Python 115、C 和 C++ 各 32、Java、Go、Rust 各 28。466 个闭合问题含恒真 155、恒假 161、双解 142、空域 8。932 组输入中得到真 444、假 464、提前退出 24。另有 18 个保护项涉及缺失外部设置或未获得局部绑定，必须保留未知，不能当作已解决。

- 按 [ECMAScript 抽象运算](https://tc39.es/ecma262/multipage/abstract-operations.html#sec-islooselyequal)区分布尔数值转换与严格相等，逻辑短路保留操作数的原始类型。TypeScript 用布尔形参和显式 `any` 局部量表达混合比较。JavaScript 的函数级 `var` 在初次赋值前取 `undefined`，按标准环境解释未被遮蔽的名称。
- [Python 表达式](https://docs.python.org/3/reference/expressions.html#comparisons)按相邻项短路计算比较链，整除向下取整。对精确二进制有理数，使用小整数分数表示真值，限制除数为非零的二次幂或负二次幂，避免把任意浮点运算当作精确有理数。
- [Java](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17.2)、[Go](https://go.dev/ref/spec#Integer_operators)、[Rust](https://doc.rust-lang.org/reference/expressions/operator-expr.html#arithmetic-and-logical-binary-operators)、[C](https://en.cppreference.com/w/c/language/operator_arithmetic.html) 和 [C++](https://en.cppreference.com/w/cpp/language/operator_arithmetic.html) 采用小范围带符号整数，除法向零截断。余数按被除数减去整数商与除数之积计算。条件短路要先确认分母非零。没有溢出测试、真实程序或运行时依赖。

相同语义的语法变体不能当成独立项目。首版原有 420 项回归、20 项探索性边界与本组分开报告，不能直接加总。

## 冻结计分协议

每个位置独立构造快照，显式请求 `guards`，随即同快照复查。首查计入构造与查询，排除语料生成和评分。要求两次响应相等，外层和事实内的 UTF-8 半开区间都精确对应选中条件。未完成时须有原因且结论为未知。确认结论须完整、原因列表为空，域为 `boolean-parameters`，输入数为 2。JS、TS、Python 的确定回答还须显式给出实参域假设。

同时核对结论及真假与提前退出的计数。闭合项缺证据列未知，结论错误、计数错误、域错误和调用错误分别列出。保护项若给出确定答案记越界断言，正确保留未知也不计入闭合命中。比较前逐条校验版本、摘要、位置、分类和计数，列出新增、保留、退步、新错误和新增越界断言。所有条目保留，不根据首测结果改变问题或规则。

```sh
python -B -m unittest tests.test_quality_primitive_oracle
python -B -m evaluation.quality.primitive_oracle > before.json
python -B -m evaluation.quality.primitive_oracle --compare before.json > after.json
```

## 首次盲测

以上协议在两次测量前已冻结，原始说明文件 SHA-256 为 `7051a12c87203c7dffc260569f28344d89f582fe5c7f213c6e62f5b2a77b3cd6`。首版 `guards.py` 摘要前缀为 `7219628b`。第二版只替换 `guards.py`（`9acb89af`）并加入 `guard_values.py`（`014b1646`）。查询入口与全部评分代码相同。

| 独立位置 | 分母 | 首版正确 | 第二版正确 | 第二版未知 |
|---|---:|---:|---:|---:|
| 恒真 | 155 | 47 | 153 | 2 |
| 恒假 | 161 | 77 | 160 | 1 |
| 双值 | 142 | 46 | 139 | 3 |
| 不可达 | 8 | 8 | 8 | 0 |
| 闭合合计 | 466 | 178 | 460 | 6 |

178 项保持，282 项从未知变为正确，退步 0 项。两版均无错误结论、域错误、计数错误或调用错误，18 个保护项均保留未知。第二版剩余 6 个闭合未知都涉及 JavaScript 的 [`var` 初值与重复声明](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/var)。其中 4 个操作数不支持、1 个数值转换不支持、1 个指令信息不全。原 [420 项有限域对照](guard_oracle.md)的结论、逐点输入数、结果计数和假设均保持一致。若后续根据这些结果改善引擎，本清单应转作回归集。

Linux x86-64、Python 3.13.5 单次测量，每组 484 次首次查询和 484 次复查。单位为微秒。

| 版本 | 首次中位数 / p95 | 复查中位数 / p95 |
|---|---:|---:|
| 首版 | 476.94 / 707.23 | 131.35 / 262.73 |
| 第二版 | 509.62 / 798.07 | 150.61 / 300.84 |
