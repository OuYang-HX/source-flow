# 按问题查看待审记录

在两份提交上用同一条规则生成前后两份记录，捕获名为 `X`。下面只查看所选布尔表达式的结果是否可能变化。

```sh
python -m jstring review --base HEAD~1 --head HEAD \
  --before before.json --after after.json --capture X \
  --facts boolean_outcomes --contract '{"inputs":"parameters"}' \
  --align-boolean-inputs --queue boolean-change --format context-pages -- draw.js
```

函数参数按声明位置对齐。SQL 用 `{"inputs":"columns","nulls":"possible"}` 按列对齐，区分假和 NULL，即使二者都不能通过 WHERE。要比较文本，将分析选项换成以下组合，并选择对应的文本读取记录和文件。

```sh
--facts argument_sources --contract '{"boundary":"function","choices":"composed-text"}' \
--align-text-parameters --queue text-change --format context-pages
```

文本按布尔形参位置逐行比较。改值、新增可达或不再可达都保留。只有两侧事实完整、对齐结果明确相等且计数一致时才暂缓。源码报错、映射或配对受限时保留整个待审队列。未配对和证据不足的项继续待审。

仅 `context` 和 `context-pages` 使用此筛选。页头 `queue.question` 是选定问题，`pending` 为原待审数，`selected` 为保留数，`deferred` 为暂缓数。`offset` 和 `omitted` 相对保留记录计数。原始 `summary`、各项判定和待审票数不变。去掉 `--queue` 可查看全部待审项。

相等仅限所选位置及指定输入契约。参数调序、调用方约束、副作用和其他位置仍需单独检查。暂缓不代表变更安全。
