# 分层名称的词法练习登记

问题限定在内存中的虚拟画册。给定两个明确的名称约定，哪几行输入能生成两者接受情况不同的标题。只验证标签分段、起点种类和折叠次数。无真实文件、网络、挂载、符号链接或权限判断。画册标签和显式条件不证明目标代码进行了同样的操作。

[第一组](album_name_cards.py)有 8 个主题，[第二组](album_style_cards.py)有 7 个。每主题校准、留出各 6 对文字，各有 3 对需复核、2 对无指定偏差、1 对未知保护。每一对独立登记两种条件下的夜间和日间接受值。符号 `|` 仅标示分段位置。第二组先按双方显式约定将 `~` 替换为反斜线，以便跨语法使用相同的无转义文字。

| 目录对照 | 只考查的词法维度 |
|---|---|
| [22](https://cwe.mitre.org/data/definitions/22.html)、[23](https://cwe.mitre.org/data/definitions/23.html) | 名称的上行预算、相对名称的上行预算 |
| [24](https://cwe.mitre.org/data/definitions/24.html)、[25](https://cwe.mitre.org/data/definitions/25.html)、[26](https://cwe.mitre.org/data/definitions/26.html)、[27](https://cwe.mitre.org/data/definitions/27.html) | 斜线下的首段、根后回退、段抵消及连续回退 |
| [28](https://cwe.mitre.org/data/definitions/28.html)、[29](https://cwe.mitre.org/data/definitions/29.html)、[30](https://cwe.mitre.org/data/definitions/30.html)、[31](https://cwe.mitre.org/data/definitions/31.html) | 换用第二种分隔符时上述四种情况 |
| [36](https://cwe.mitre.org/data/definitions/36.html)、[37](https://cwe.mitre.org/data/definitions/37.html)、[38](https://cwe.mitre.org/data/definitions/38.html) | 是否承认指定的根起点，区分两种分隔符 |
| [39](https://cwe.mitre.org/data/definitions/39.html)、[40](https://cwe.mitre.org/data/definitions/40.html) | 字母加冒号的相对起点、双分隔符前缀。没有验证具体的盘符、服务器或共享语义 |

[统一采集](caption_trial.py)复用十种过程语法的完整实参定位和 SQL CASE 定位。每组 990 个位置。SQL 分别考查 FALSE、TRUE、NULL。核对每侧接受行、偏差行以及实际队列。未知保护必须留审，未标注候选计数并全部保留。以仅定位的队列作为基线。

[独立词法对照](album_reference.py)只读 [Go 1.23.6 path 的测试数据](https://github.com/golang/go/blob/go1.23.6/src/path/path_test.go)，核对全部 36 项的折叠文字。另由 0–5 个名称片段组合成 21,875 个输入，使用 Python `posixpath.normpath` 分别处理去掉起点的相对部分、根内部分，对照三项输出。固定输入及上游哈希，跨系统对照结果摘要。两项都不计入语法练习分母。
