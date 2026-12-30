# 给 C++ 指针字段指定复制声明约定

本练习复用 [copy_members](copy_members.md) 的 C++23 声明事实。调用者可以指定普通指针字段对应的类应以何种形式声明复制构造与赋值。约定仅要求源程序中可观察的声明形式及有限的默认删除状态。没有显式约定时策略始终未决。指针所有权、对象的实际可移动性、访问控制、函数体行为和业务风险都不在结论内。

[MITRE CWE-1098](https://cwe.mitre.org/data/definitions/1098.html) 涉及指针数据与配套的复制或构造控制。本练习只核对声明和外部给定的形式要求。C++23 规则参考 [WG21 N4950 的构造函数条款](https://github.com/cplusplus/draft/blob/n4950/source/classes.tex#L1260-L1454)和[赋值条款](https://github.com/cplusplus/draft/blob/n4950/source/classes.tex#L1540-L1716)。用户声明移动成员可能使隐式复制成员被删除。显式默认的复制成员仍需单独判断。即便两项复制均被删除且另有显式移动声明，也没有证明该类在任意调用位置可以移动。

## 预登记

只解析课堂画板的文本，不经编译、预处理或执行。12 种人工标注的复制及移动声明安排与 3 种字段布局组成 36 个不同类。每个类使用 4 种显式契约。144 个可判定查询共用这些类，不能视作 144 份独立程序。另有 18 个应保留未知的控制，共 162 项。两种复制操作分别核对声明形式和生效状态，移动成员只核对显式声明的形式和完整位置。字节区间按 UTF-8 半开区间，行号从 1 起。

| 契约 | 复制构造要求 | 复制赋值要求 |
|---|---|---|
| ordinary | 隐式或显式默认且未被删除 | 同左 |
| written | 手写定义或显式删除 | 同左 |
| blocked | 在声明模型中被删除 | 同左 |
| split | 隐式或显式默认且未被删除 | 在声明模型中被删除 |

先按独立手写表确定每个类的预期形式和状态，再按顶层常量指针约束补充赋值删除条件。字段和成员函数位置来自模板生成的字符串区间，不查询解析器。正反情况都要求整体判断、逐字段两项匹配、声明坐标和状态全部一致。控制题包括无契约、字段错位、静态或非指针成员、跨快照位置、重复与过量要求、冲突约定、复制仅声明未在类内定义以及未支持的类结构。控制题必须没有匹配决定，保留可用的原始声明事实。旧版 `copy_members` 单独比较共同的声明事实，不将它没有提供契约判断算作误判。

另用 [LLVM 20.1.8 既有教学清单](public_cpp_members.md) 的独立源码标注复验声明位置。保留 39 个类的全库存，普通类比较两个复制成员的形式及坐标、记录坐标、显式移动声明的位置与形式。派生类和模板单列为不适用。原文及等长改名的复核分别统计，未增加分母。此栏没有上游策略真值，全部不给策略，不能将上游警告解释为指针处置要求。复用本地已有的固定原文和许可证，全程只读，不下载或分发这些测试文件。

## 仅显式启用的 Python 接口

选择顶层类或结构体的完整说明符，或声明中的类型名。策略绑定到同一快照的同一选点。每个 `CopyRequirement` 绑定字段名本身。后两项都是允许出现的 `(form, status)` 对的元组，顺序依次为复制构造和复制赋值。以下示例假定调用方已有同一分析快照中的流、文件、语法节点和所属单元。

```python
from jstring.copy_policy import CopyPolicy, CopyRequirement, describe

constructor = (("implicit", "defaulted"), ("defaulted", "defaulted"))
assignment = (("deleted", "deleted"),)
requirement = CopyRequirement(field_name_node, constructor, assignment)
policy = CopyPolicy(file, class_node, (requirement,))
answer = describe(flow, file, class_node, unit, contract=policy)
```

该约定允许隐式或显式默认且未删除的复制构造，只允许源码明确写出的删除赋值。允许的组合还有 `("implicit", "deleted")`、`("defaulted", "deleted")` 和 `("handwritten", "handwritten")`。允许列表同时填写形式和状态，以便区分省略、显式默认或删除声明。没有为未列出的字段推定要求。

每个类的两个复制操作服务于全部字段。可指定 1 至 32 个不同的普通非静态指针成员。同一操作对各字段的允许集合须有公共选项。跨文件、跨树、字段重复、选中非指针、条件冲突、空列表或超额的约定均未决。一项复制仅声明而无类内定义时，两项复制操作的整体判断保持未决。未知时不输出任何部分匹配判断。

| 输出 | 含义 |
|---|---|
| `declarations` | 保留原 `copy_members` 的位置、形式、状态、已知删除原因和原有边界 |
| `explicitMoves` | 按源码顺序列出显式移动构造和移动赋值的 kind、form 和 site。空列表表示未出现，空值表示无法建模 |
| `bothCopiesDeleted` | 两个已知复制状态是否均被删除。只要复制状态缺失就保留空值 |
| `checks` | 按源位置列出选定字段的两个布尔判断，不检查函数体是否复制了该字段 |
| `verdict` | 全部匹配为 `meets`，有明确偏差为 `deviates`，无约定或证据不足为 `unknown` |

声明提取沿用原有类边界与签名识别，额外检查直接成员中的函数声明符。输入沿用 32 KiB、4,096 个语法节点、128 个直接成员等限制。每项约定的两个轴各最多 6 个选项。无需分析调用者、继承图或目标程序的运行。该独立接口不在默认查询中执行。

## 复验

在项目根目录执行。最后一条是独立的可选校验，输入目录应含旧协议登记的四个上游教学文本及许可证。全部样例仅由静态语法分析器读取。

```sh
python -B -m evaluation.quality.copy_policy --manifest > panel.json
python -B -m evaluation.quality.copy_policy --baseline > original.json
python -B -m evaluation.quality.copy_policy > policy.json
python -B -m evaluation.quality.copy_policy --reverse > reverse.json
cmp policy.json reverse.json
python -B -m unittest tests.test_copy_policy tests.test_copy_members
python -B -m evaluation.quality.copy_policy --external "$LLVM_FIXTURES"
```

按紧凑、排序键的 ASCII JSON 加末尾换行保留输出。首轮配对采用原 `copy_members.py` 模块，其 SHA-256 为 `61faae2d0c06de28a01b6b8577b0496edc5c2ca1db615e219ec969f53ce989c2`。

| 对象 | SHA-256 |
|---|---|
| 输入与独立真值 | `fa17950600556ccacaa2ef3b626d1fa27be4ceb9040e92b91ae2d635741a9f54` |
| 生成和评分代码 | `b92c41bc13a5d6a4ba04ed8d825cf2e771600a55fa7a1fcc5cfad6bc6948fc31` |
| 旧接口首次输出 | `c039a2554ec9cb04f4048ee681bed1717cb8b17656c4bfdebc4c6bdc9f477f84` |
| 新模块 | `38502e0469ab4bb09befeb47b96fd1c4344dd067c734410a1a097b5c60446481` |
| 新接口首次输出 | `b11c9454b06800564c0b6a9d6e3da12c2259e292d32f16b63a48dac4b1a9416b` |
| 旧公开清单的位置校验 | `64a8df12367af1dc177a6c9177f89261c79d86b0509c6df33340cfe9db622d1b` |

首轮 36 个符合、108 个偏差、18 个未决均与预登记一致。180 个字段检查逐项吻合，声明部分在 162 项中与旧接口原答相同。同一选点重复查询和正反序结果一致。原版没有提供契约判断。公共清单中，36 个普通类的类位置、72 个复制操作的形式与位置、20 个显式移动声明的位置与形式均与旧版独立源码标注一致。另 3 个派生或模板类保留未知。全部 39 个选择在没有契约时均未给策略判断，原文和等长改名得到相同计数。

单核交替 8 轮，每侧 1,296 次首查和同样数量的复查。用 `--timings` 单独记录，首查含快照和选点建立、契约绑定与首次加载，复查沿用同一选点和约定。旧版 Inspector 的首查中位数与 P95 为 130.26 和 184.88 微秒，复查为 13.99 和 19.34 微秒。独立策略入口首查为 149.67 和 235.26 微秒，复查为 88.09 和 145.60 微秒。旧入口复用 Inspector 的结果缓存，新入口每次重验约定并读取声明，复查成本更高。
