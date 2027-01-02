# 异常声明的范围和处理顺序

`exception_declaration` 检查 Java 的整个 `catch` 子句或 `throws` 声明以及 Python 的整个 `except` 子句。它复用[异常路径](exception_routes.md)的内置类型层次和名称解析。

```python
def paint():
    try:
        draw()
    except LookupError:
        fallback()
    except (IndexError, KeyError):
        retry()
```

若 ast-grep 选中第二个 `except`，可用以下契约。

```json
{"property":"shadowed-catch"}
```

两个类型都已被前面的 `LookupError` 覆盖，第二个处理器没有剩余匹配类型。改成 `(IndexError, ValueError)` 后，`ValueError` 仍能匹配。`prior` 保留先前声明的源码范围，`dispatched` 给出它们依次接手的内置类型，`coveredEarlier` 和 `remaining` 给出当前声明被覆盖与剩下的部分。

| 属性 | 回答的问题 |
| --- | --- |
| `general-catch` | 捕获列表是否含通用类型，或使用了裸 `except` |
| `general-throws` | Java 声明抛出的类型中是否含通用类型 |
| `shadowed-catch` | 当前声明的全部匹配类型是否已被前序处理器覆盖 |
| `overlapping-catch` | 当前声明是否与前序处理器存在重叠 |

通用类型限定为 Java 的 `java.lang.Exception`、`java.lang.Throwable` 以及 Python 的 `Exception`、`BaseException`。仅在内置层次和作用域可以核实时回答。未知类型、名称遮蔽、通配导入歧义、Python 异常组、Java 多重捕获中的继承冲突都保留复核。单个声明最多 8 个备选类型，每个 `try` 最多 32 个处理器。`exception-declaration` 队列复核两版的声明和先后顺序。

这项检查不预测代码是否抛出异常。若需检查进入处理器后的响应，使用[处理路径](handler_response.md)。

## 冻结结果

[预先登记](exception_declarations_plan.md)的通用声明题覆盖 Java 和 Python 的 CWE-396 以及 Java 的 CWE-397。校准和留出各有 12 正、12 负、6 未知。两端 48 个确定判断均与手标一致，12 个未知留队。60 个命中保留 36 个。覆盖关系另有单测，未合并进这组分数。

[原始结果和选择器](results/exception_declarations/) · [用例](../../tests/test_exception_declaration.py)
