# 画签上的标记还在吗

只看最后一次也是唯一一次 `paint(out)` 收到的文字。布尔参数 `day` 为假时用夜间画签（行 0），为真时用白天画签（行 1）。`matching` 手工列出仍有标记的行。有一行或两行命中就记 `present`，两行都没有就记 `absent` 和 `[]`。两行都命中时记 `[0, 1]`，换昼夜不会改变判断。

- **relative（796）** 的标记是单个 ASCII 空格。Java、JavaScript、TypeScript、TSX、ArkTS 用 `trim()`，Python 用 `strip()`，Go 直接导入 `"strings"` 并用 `strings.TrimSpace(label)`。只去掉两端所有空格。`" ink "` 变成 `"ink"`，全空格变成空串，`" fog  mist "` 中间两个空格都留下。
- **absolute（797）** 的标记是 `~`。校准题删第三个字符，留出题删第四个字符。以第三个为例，Python 和 Go 拼接 `label[:2] + label[3:]`，Java 拼接 `label.substring(0, 2) + label.substring(3)`，其余四种语言拼接 `label.slice(0, 2) + label.slice(3)`。`in~ky` 得到 `inky`，`ink~y` 得到 `in~y`，`s~~ea` 得到 `s~ea`。每次只删一位，前后都留有文字。

七种语法各含两种模型，每个组合在校准和留出两组各有两正、两负、两保护，共 168 题，三种答案各 56 题。校准保护题引入外部画签或外部调色函数。留出保护题引入未知对象的方法或动态前缀长度，另有外部追加文字。外部函数未定义，约定外部画签长度与原文相同，动态前缀长度为 2 或 3。保护题均记 `unknown` 和 `None`。

片段只供阅读。调用和实参的起止位置都是从零开始的 UTF-8 字节半开区间。测试读回 ASCII 字面量和表达式，分别检查字母之间是否夹着空格、被删位置之外是否还有标记，不执行片段。
