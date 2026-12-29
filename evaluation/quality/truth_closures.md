# 闭包、默认值与赋值时序的最终留出组

## 预登记边界

观察所选表达式在其实际求值时点的真值。函数对象创建、默认参数初始化和读取捕获绑定是不同的事件。每次只选一个完整表达式，不证明该位置一定被外部调用或处于某条可达路径。选定默认表达式时，只对该表达式被要求求值的情形提问。直接向形参传值而跳过初始化的调用不提供该位置的观察结果。

只使用普通内建值、局部布尔值、短数组和自有字段。无代理、原型污染、重载、访问器、并发写入、反射和动态代码。外层函数的两个普通实参先转成布尔值，其后只使用这两个真值和局部状态。内层函数只在外层末尾返回，之前不调用、不传递、不存入外部可访问的位置。没有其他闭包在返回后写这些绑定。若内层函数体或延迟默认值实际被观察，外层返回前的写入已完成。直接调用、回调和任意逃逸时间均不在域内。

[生成器](truth_closures.py)独立于被测实现与既有预测。仅用 Tree-sitter 检查完整语法、UTF-8 半开字节区间、选区父节点及所属字段。不运行、编译或导入教学输入。TypeScript 只观察保留词法作用域与原生参数初始化语义的现代 ECMAScript 运行时解释，不假设这些表达式通过编译器诊断，也不推断降级转译结果。

## 时序模型

24 个局部状态变化分别手算定义时与返回后的两行证据，每行按 `00`、`01`、`10`、`11` 穷举两个独立布尔输入。`T`、`F`、`!` 表示正常真、正常假、求值异常。`pythonDefault` 保存 Python 定义时求默认值的结果，`afterReturn` 保存无默认值版本的闭包体在外层返回后的结果。每个时点另用真值位集合及异常位集合独立检查。顺序变化、局部重绑定、条件赋值、重叠目标写入及原引用的后续变化均按时点区分。

| 观察 | Python | JavaScript 和 TypeScript |
|---|---|---|
| `create` | 先计算默认值。成功则创建函数对象，真值为真，失败则保留异常。 | 创建函数对象时不求默认值或函数体，真值为真。 |
| `initialize` | 默认表达式使用定义时外层环境。 | 初始化发生在调用时，按外层已完成的写入取值。 |
| `capture` | 无默认值的独立版本，函数体读取外层返回后的绑定。 | 同左，读取闭包持有的绑定。 |

前两个位置共享原始源码，但选区不同。第三个位置采用无默认值版本。即使定义时默认值必然失败，也没有从那条失败路径臆造函数体的后续结果。

另有 12 个参数与作用域对照。4 个 `selected` 只要求指定初始化器被求值，其他实参不影响该读取。2 个 `earlier` 将较早形参分别按省略、显式假、显式真排列。Python 定义时与未来传参无关，三列保留同一个外层结果。JavaScript 和 TypeScript 在初始化后续形参时可以读取先前绑定。6 个 `argument` 按省略、显式假、显式真区分实际形参，保留调用方覆盖默认值的可能性。题中只依赖这些实参的布尔真值。JavaScript 对应形参缺省或值为 `undefined` 时进入默认值分支。

Python 依据[函数定义](https://docs.python.org/3/reference/compound_stmts.html#function-definitions)、[匿名函数](https://docs.python.org/3/reference/expressions.html#lambdas)、[名字解析](https://docs.python.org/3/reference/executionmodel.html#resolution-of-names)及[赋值顺序](https://docs.python.org/3/reference/simple_stmts.html#assignment-statements)。多目标赋值先取得右侧的值，再按左侧顺序写入。JavaScript 依据 ECMAScript 的[箭头函数创建](https://tc39.es/ecma262/multipage/ecmascript-language-functions-and-classes.html#sec-runtime-semantics-instantiatearrowfunctionexpression)、[形参绑定](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-functiondeclarationinstantiation)和[解构赋值](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-destructuring-assignment)，另参见 [MDN 默认参数作用域](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Functions/Default_parameters)。初始化器看不到函数体内另建的局部环境，同名形参及尚未初始化的后续形参按各自绑定处理。

## 固定分母

| 语言 | 无条件真 | 无条件假 | 条件真 | 条件假 | 双向 | 必经异常 | 位置数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Python | 32 | 21 | 9 | 5 | 8 | 9 | 84 |
| JavaScript | 39 | 18 | 5 | 5 | 9 | 8 | 84 |
| TypeScript | 39 | 18 | 5 | 5 | 9 | 8 | 84 |
| 合计 | 110 | 57 | 19 | 15 | 26 | 25 | 252 |

| 时点或作用域 | 无条件 | 有条件 | 双向 | 必经异常 |
|---|---:|---:|---:|---:|
| `create` | 65 | 4 | 0 | 3 |
| `initialize` | 44 | 12 | 7 | 9 |
| `capture` | 45 | 12 | 6 | 9 |
| `selected` | 8 | 0 | 0 | 4 |
| `earlier` | 2 | 0 | 4 | 0 |
| `argument` | 3 | 6 | 9 | 0 |

两张表切分相同的 252 个位置，不能相加。完整源码按字节去重为 168 种，选区原始字节为 65 种。与此前四份真值输入逐字节比较，两种交集均为空。相同模板、语言及源码中的关联位置不视作独立统计样本。

## 冻结与复现

沿用[局部真值判分协议](truth_oracle.md#查询与判分)。单个位置只向 `Inspector.at` 传文件、起止偏移及 `facts="truth"`。按 `closed`、`normal`、`mixed`、`abrupt` 四类分别记录。无条件要求所有列正常且方向一致。有条件要求存在正常见证及异常见证，正常结果方向一致，且回答明确列出 `normal evaluation`。额外假设与缺失必要假设分别保留。双向与空正常域只接受有原因的未知。错位、缺项、错误方向和格式问题沿用原规则。`groups`、`languages`、`stages`、`cases` 和 `details` 按不同粒度回查同一清单。

| 锁定项 | SHA-256 |
|---|---|
| 输入 JSON | `de91dfdb0b6f2cb349679a118f1baf4360e5d0754282690dd54c7043487c5f22` |
| 标签与时序证据 JSON | `d941d32f8150be0a66a8d06bdb89b3c170e6873978f0c3d1a3324c484c4ba106` |
| 评测程序 | `042379886ef68a2dec7efa57a0b96aa123c54d6ff71c87897730c873c42c52eb` |
| 复用判分模块 | `13283b5413babe75c0135ebb6e7450a716b85a60d78d1448212a713f4141538c` |
| [生成与见证测试](../../tests/test_quality_truth_closures.py) | `10aa55be3e7fb828e41a7e3be9e240faedb9a3bdf8379c8bc41619fdba88d7d0` |

本轮只冻结输入、核对标签与定位，七项测试未加载引擎、生成预测或运行评分。复核使用空目录，输出不会覆盖已有文件。

```sh
python -B -m evaluation.quality.truth_closures freeze --inputs "$out/inputs.json" --labels "$out/labels.json"
python -B -m unittest -q tests.test_quality_truth_closures
```

后续独立盲测接口为 `predict --inputs ... --predictions ...`，输出封存后使用 `score --inputs ... --labels ... --predictions ... --out ...`。
