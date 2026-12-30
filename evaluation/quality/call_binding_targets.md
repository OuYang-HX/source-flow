# Python 目标绑定的跨平台复核

[51 个冻结位置](call_binding_targets.json)保存的是原来的课堂文本、半开 UTF-8 字节区间、方向、问题集合和隐式接收者数量。首测时文件名为 `identity-inputs.json`。现在的[重放程序](call_binding_targets.py)直接读这份输入，无需从测试代码重建。它只调用公开的 `Inspector.at_many`，不导入、编译或执行目标文本。

## 三个互不相加的分母

| 输入 | 计分单位 | 复核结果 |
| --- | --- | --- |
| [直接调用](call_binding.md) | 86 个位置 | 56 条条件结论，30 条未知保护 |
| 目标身份与方法 | 51 个位置 | 11 条相容，8 条不相容，32 条未知保护 |
| [已知的 Pylint 回放](public_call_binding.md) | 110 个调用点，26 条目标诊断 | 10 个调用相容，4 个不相容，96 个未知。6 条诊断条件相符，20 条未知 |

第二组包含两个普通对照、七个身份装饰和十个描述符调用，以及 32 个有意超出范围的控制。添加这两类支持前只有两个普通对照有结论。这里的身份要求每层装饰器直接返回其唯一形参。只有普通实例方法在最前方插入接收者。类上的普通函数访问不自动补入实参。调用可达性、表达式正常求值和未发生外部改写仍属前提。

## 从项目根目录复核

使用项目锁定的 Python 依赖，以下 `python` 指该环境的解释器。所有输出必须为新文件。将各平台的源文件保持为同一版本，直接使用相同的相对命令。第一个命令读取并核验原始目标清单，按固定 UTF-8 和 LF 生成规范副本。第二个命令为每个位置写出整份 `call_binding` 事实，包括未知原因、声明证据、参数槽和来源。

```sh
python -B -m evaluation.quality.call_binding_targets freeze inputs.json
python -B -m evaluation.quality.call_binding_targets call_binding targets.json
python -B -m evaluation.quality.call_binding call_binding ordinary-after.json
python -B -m unittest discover -s tests -p "*call_binding*.py"
```

公开对照另需本地的 `INPUT/official` 和 `INPUT/protocols/index.json`。前者包含已登记的 [Pylint 提交](https://github.com/pylint-dev/pylint/tree/8b8a4f5cda0a09198d0e72c084a2246ebea992d2/tests/functional)中的 LICENSE 及 [五对原始文件](public_call_binding.py)，保持 tests/functional 的目录结构与原始字节。后者是预先冻结的位置清单。原始第三方文件不随本项目分发。它们属于公开课堂文本，不需要真实项目、用户私有数据、网络凭据或运行环境配置。

```sh
python -B -m evaluation.quality.public_call_binding freeze INPUT/official index-check.json
python -B -m evaluation.quality.public_call_binding arity INPUT/official public-before.json --manifest INPUT/protocols/index.json
python -B -m evaluation.quality.public_call_binding call_binding INPUT/official public-after.json --manifest INPUT/protocols/index.json
python -B -m evaluation.quality.call_binding_targets public public-full.json --folder INPUT/official --manifest INPUT/protocols/index.json
```

最后一个命令复用原始调用清单，额外导出全部 110 个位置的原始事实。它不改变诊断选择或计分。清单和结果均不内嵌第三方源码、参数名或实参值。输出文件中保留公开夹具相对路径、坐标、索引、角色和原因。两种 `call_binding_targets` 查询都可追加 `--compare REF.json`，会比较全部 JSON 字段和数组顺序。不同版本允许保留漂移输出再单独复核。普通回放脚本沿用平台文本换行格式，跨平台优先比较解析后的 JSON。

| 固定内容或规范化输出 | SHA-256 |
| --- | --- |
| inputs.json | `d9de2d81f3ab30bb1c88d7d818acfacaa0d379ef6c58fff94ceaf88885f1221e` |
| targets.json | `eefa2d809bc9a40ec559410271dfe48d95ef49dd81306315287a078e5238a5e5` |
| 公开位置清单的紧凑 JSON 摘要 | `0f333c08b916deeed7d7b4875f377c0b33cdf0425c64e723ac9930f70c166278` |
| public-full.json | `1f278a2ee7479ab10ac3336ec5ab2b1e9bef2039330e2c5587d52805a6a20bb2` |

## 补充边界与成本

独立复核发现，实参中的赋值表达式可能使调用目标或类名成为整个函数的局部变量。补充路径现在检查完整词法绑定。另按 [Python 类内私有名称改写](https://docs.python.org/3.13/reference/expressions.html#private-name-mangling)对涉及这类参数名的方法保守返回未知。顶层的函数专属返回和暂停语法不作为普通调用上下文。新增开发反例单独测试，不并入原样本。

同模块的语法检查和封闭声明摘要以快照中的根结点为键，最多保留 128 个根。失败时缓存稳定原因文本，不保留异常对象。单次检查遍历有界的模块和声明，后续不同点仍独立求目标与实参形状。Linux 单进程、冷快照、每组 61 个查询、五轮 CPU 中位，使用同一公共调度和自写合成文本。未解析直接名称约 40.2 → 7.2 毫秒，未解析属性约 39.5 → 5.8 毫秒，模块动态屏障约 12.9 → 2.7 毫秒。普通直接调用约 9.3 → 9.4 毫秒。此项仅反映特定小样本，未做跨平台性能推断。
