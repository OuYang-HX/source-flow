# Go 1.27.0 标准库导入路径与包名

## 依据和范围

[Go 导入声明规范](https://go.dev/ref/spec#Import_declarations)规定，省略本地别名时，
默认名称取自所导入包的 `package` 子句。路径最后一段无法替代这个声明。
本表固定使用 [Go 1.27.0 官方源码归档](https://go.dev/dl/go1.27.0.src.tar.gz)，
摘要可在 [Go 官方发行清单](https://go.dev/dl/#go1.27.0) 核对。

| 对象 | 数量或 SHA-256 |
| --- | --- |
| 归档字节数 | 35080395 |
| 官方归档摘要 | `7002403d7cc44529ef6d26f69a44818263395ead7c16c05a5808ae047ebeb0e5` |
| 发行版内已冻结的 API 清单 | 28 份，177 个不同包路径 |
| 纳入一致性检查的包头 | 1920 |
| 单独声明常规 ignore 条件的文件 | 55 |
| 名称不明或有冲突的候选目录 | 0 |
| 表中路径 | 189 |
| 路径与声明名有序表摘要 | `9bd5d5e7a4b71c6929bfa0823c8a739987ebdcda788e1d5732b53cd7aa9c7d67` |

表摘要按路径升序排列，每行使用路径、单个制表符、包名和 LF，以 ASCII 编码。
仅提取路径和声明名元数据。归档及其实现源码不随本表分发。

先核对归档内 [Go API 检查器清单](https://go.dev/api/README) 中
`api/go1.txt` 到 `api/go1.27.txt` 的包路径。这份官方清单记录 API 特征，
没有为所有目录提供声明名，也不能覆盖所有无导出特征的包。
生成器复用这些路径检查覆盖情况，名称由同一归档内的包头确定。两者共用一个发行版来源。
177 个路径全部核对通过。另外 12 个具有一致声明名的标准包目录为
`arena`、`crypto/boring`、`crypto/tls/fipsonly`、`runtime/asan`、`runtime/msan`、
`runtime/race`、`runtime/secret`、`simd`、`simd/archsimd`、`syscall/js`、`time/tzdata` 和 `unsafe`。

这是跨平台、跨构建条件的名称表。个别路径只在特定平台、构建标签或实验配置下存在。
例如 [Go 1.27 发布说明](https://go.dev/doc/go1.27) 中说明了部分新包的构建条件。
名称查表不保证当前环境可构建、可导入、具有任何特定接口，或当前项目使用这个版本。

## 生成和核验

用 Python 3.11 或以上版本，在项目根目录执行。示例把归档放在仓库外的独立临时目录。

```sh
workdir="$(mktemp -d)"
source_file="$workdir/go1.27.0.src.tar.gz"
curl --fail --location --proto '=https' --proto-redir '=https' \
  'https://go.dev/dl/go1.27.0.src.tar.gz' --output "$source_file"
python -B -m evaluation.quality.go_packages "$source_file"
python -B -m unittest -q tests.test_go_packages
```

默认命令只核对现有表，内容不符时返回非零状态。
如需从同一归档重新生成，显式运行以下命令。

```sh
python -B -m evaluation.quality.go_packages "$source_file" --write
python -B -m evaluation.quality.go_packages "$source_file"
```

生成器在解析归档之前校验固定 SHA-256。只按流读取普通文件，不将成员解压到文件系统，
不安装工具链、不调用 Go、不编译或执行归档中的程序。`--write` 仅更新
`jstring/go_packages.py` 两个标记之间的常量和映射。升级版本需要重新核对官方摘要、
所有清单路径、目录差集、条件约束和例外，再更新冻结测试。

1. 路径以归档 `go/src/` 下的相对目录为准。排除命令、内部目录、供应商副本、测试数据、
   隐藏和下划线目录或文件、测试文件、嵌套模块，以及只为预声明标识符提供文档的
   [builtin](https://pkg.go.dev/builtin)。目录名限定为当前发布版的简单 ASCII 片段。
2. 依据 [Go 构建约束](https://pkg.go.dev/cmd/go#hdr-Build_constraints)，
   排除单独标记 `ignore` 的辅助程序。对其他候选文件一律保留其平台和条件变体，
   不按生成器所在机器筛选。每个文件最多检查前 64 KiB，跳过前导注释后仅识别包声明行。
3. 同一目录的全部候选包声明必须一致。无法解析、存在多个名字、包名为 `main` 或
   空白标识符的目录均不进入映射。若由此无法覆盖冻结 API 路径，生成中止。
   本次只有 `encoding/json/v2` 和 `math/rand/v2` 的末段与声明不同，
   实际名称分别是 `json` 和 `rand`。两处均从包头得出。

## 查询接口

`standard_name(path)` 返回包声明名。`import_name(path, alias=None)` 可查询普通显式别名。
两者都先确认完整标准包路径。传入字符串字面量的原始内容，只移除匹配的外层定界符，
保留内部原拼写。不预先解码转义、不清洗路径、不折叠大小写。第三方、点路径、
带转义或未经确认的拼写均返回 `None`。

别名限定为 1 至 256 个字符的简单 ASCII 标识符，排除 [Go 关键字](https://go.dev/ref/spec#Keywords)。
点导入和空白导入都没有单一本地限定符可用。`init` 和非 ASCII 别名在本子集保守留空。
调用方仍须核对文件作用域内的同名冲突和使用位置的局部遮蔽。

运行时只保存只读映射及少量元数据，不查询文件、网络或本地 Go 环境。
固定归档重新生成后与工作区表逐字节相同。10 项纯 Python 测试通过，
包括全表有序摘要、别名、未知路径、虚构条件包头冲突和错误归档摘要。
Linux x86-64、Python 3.13 下，7 轮各遍历全表 1000 次。
每轮总耗时除以 1000 后，中位数为 14.5 微秒，涵盖 189 个路径，不含模块导入。
