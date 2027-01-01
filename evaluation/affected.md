## 按改动选测

在仓库根目录传入一个或多个相对路径。直接按改动运行测试，或只查看建议的依据。没有匹配项时 `--changed` 会退出，只有显式传入 `--all` 才做全量发现。

```sh
python -m evaluation.check --changed jstring/arity.py
python -m evaluation.affected jstring/arity.py --explain
```

默认按名称排序输出一行测试模块，`--explain` 输出模块到依据列表的 JSON 映射。退出码 0 表示有建议，1 表示无匹配，2 表示输入或解析错误。

只接受 tests、jstring、evaluation 及 evaluation 下 quality、cwe、paired 各目录直属的 Python 文件路径，允许已删除的文件。静态读取 tests 和 evaluation/quality 的直属 Python 源码，依据改动测试、同名、直接导入、下划线转连字符后的事实名字面量和同名评测的一层反向导入推荐。字面量可能偶然同名，动态引用或更深依赖可能遗漏。建议仅供局部验证，不能证明其余测试不受影响。
