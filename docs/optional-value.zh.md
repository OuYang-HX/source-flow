# 这个实参还有可能为空吗

先用已有规则定位完整调用，例如 `emit($BRUSH)`。当项目约定 `pick()` 每次独立返回一支画笔或空值时，可以给这条规则单独配置 `review --plan`。

```json
{
  "paint-line": [
    {
      "match": true, "fact": "optional_value", "queue": "optional-value",
      "contract": {"provider": "pick", "argument": 0}
    }
  ]
}
```

`argument` 从 0 开始。下例的 `old` 和 `brush` 起初指向同一次返回。第二次赋值仅改变 `brush`。检查 `old` 能排除第一次取空，第二次仍然可能取空。

```python
def draw():
    brush = pick()
    old = brush
    brush = pick()
    if old is None:
        return
    emit(brush)
```

按源码中的供应调用从低位到高位编号。位为 1 表示该次取到了画笔，未经过的调用允许任一位值。上例 `reachedRows` 为 `[1, 3]`，`missingRows` 为 `[1]`，`selectedOrigins` 为 `[1, 1]`，两行都读取第 2 次结果。显式空值用来源 `-1` 表示。行数是输入组合数，不能用来推算真实概率。

| 结论 | 解释 | 专用队列 |
| --- | --- | --- |
| `present` | 至少一个可达组合让实参为空 | 保留并提供首个见证 |
| `absent` | 至少一个组合可达，所有可达组合均有值 | 复算通过后可暂缓 |
| `unknown` | 无可达组合、表达式未建模、绑定不明或超限 | 保留 |

配对 PR 要求两侧问题和假设一致，且都能复算 `absent`。默认检视仍保留这些依赖契约的结论。精简上下文只含来源行、下标、数量及首个见证等信息。完整结果另存匿名槽位和语句位置，便于回放。

## 语言和边界

| 语法 | 典型写法 |
| --- | --- |
| Java | 同类静态方法，`Object a = pick();`，`a != null` |
| JavaScript、TypeScript、TSX、ArkTS | `let` 或 `const`，`a !== null`。契约的空值为 `null`，不包含 `undefined` |
| Python | `a = pick()`，`a is not None`，不假设自定义相等运算符的行为 |
| C、C++ | 普通 `int *` 局部指针，与 `0` 或 C++ 的 `nullptr` 比较 |
| Go | `a := pick()`，`a != nil`，按指针值建模 |
| Rust | 可复制的 `Option<i32>`，`a.is_some()` 或 `a.is_none()` |

选取无参过程中的独立调用。支持赋值、分支、逻辑组合、提前返回和显式空值。最多 8 个独立来源、32 个外层局部槽位和 12 层分支。动态调用、无模型的转换、循环、非局部写入和有歧义的绑定留给复核。分析仅解析提供的源码。

## 证据范围

[冻结的画笔练习](../evaluation/quality/optional_paints_plan.md)在上述十种语法各设校准与留出组。每组 40 个可空、40 个必有值、20 个未知，两个分组共 200 个指定位置。Linux 和 Windows 结果一致，160 个有标签的观测全部符合预期，40 个未知全部保留。专用队列从 200 个指定位置减至 120 个。连同 402 个无标签的其他命中，实际总数从 602 降到 522。

该练习只检验 CWE-690 相关的可空返回值前提。调用可能接收空值并不证明它会解引用，也不代表实际项目的漏洞或误报率。
