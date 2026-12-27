# 解析器来源

求值器和 ast-grep 是两个独立的进程。`jstring` 直接使用 Python 的 Tree-sitter 绑定。`ast-grep/` 下的两个动态库只为重新生成示例匹配结果准备。回放已有记录和使用 `jstring at` 都不需要加载它们。

在本目录运行 `shasum -a 256 -c SHA256SUMS` 可以对照[校验清单](SHA256SUMS)检查仓库内的两份动态库和三份 wheel。

## Python 安装

项目的 `uv.lock` 固定了 wheel 和校验值。仓库提供 Apple Silicon macOS、Windows x64 和 Linux x86-64 的 ArkTS 0.3.0 wheel。后两者由[维护工作流](../.github/workflows/parser-wheels.yml)从固定的上游压缩包预先生成，见[对应记录](https://github.com/OuYang-HX/source-string-eval/actions/runs/52134939305)。Linux 包在 Ubuntu 24.04 上生成，未验证其他 libc 环境。维护工作流只手动触发。使用和测试工具时均可通过 `uv sync --locked --no-build --no-install-project` 跳过任何本地构建。词法和语法解析不会编译被分析项目。各平台的安装与回归结果见 [自动测试](https://github.com/OuYang-HX/source-string-eval/actions/workflows/tests.yml)。

在上述平台从分发 wheel 安装时，需要同时提供 ArkTS wheel。可在解压后的源码目录执行下面的命令，把最后一个路径换成主程序 wheel 的实际位置。

```sh
uv pip install --only-binary=:all: --find-links vendor dist/source_string_eval-0.5.0-py3-none-any.whl
```

## 额外的原生语法库

- [ArkTS 0.3.0](https://github.com/harmony-contrib/tree-sitter-arkts/tree/9a97c1e6ac93bc07732c15050a0e560bc63c8d78) 使用同一上游快照的 Python 绑定、`src/parser.c` 和 `src/scanner.c`。随附 [MIT 许可](tree-sitter-arkts-LICENSE)。
- [SQL 0.3.13](https://pypi.org/project/tree-sitter-sql/0.3.13/) 的 `src/parser.c` 和头文件来自与 uv.lock 一致的源码包。源码包未含外部扫描器，使用上游 [v0.3.13 的 scanner.c](https://github.com/DerekStride/tree-sitter-sql/blob/v0.3.13/src/scanner.c)，SHA-256 为 `9730b26a8b3c39d6ecaef4c7c7565d76ea30e4365791d6d764fb2c3c70f20d90`。随附 [MIT 许可](ast-grep/sql-LICENSE)。

`ast-grep/*.dylib` 是在 macOS arm64 上以 clang 的 `-dynamiclib -std=c11 -O2 -Isrc` 参数从各自的 `src/parser.c` 和 `src/scanner.c` 构建的本机库。若在其他操作系统用 ast-grep 重新生成混合样例，需要提供该平台对应的语法库并调整 [sgconfig.yml](../examples/polyglot/sgconfig.yml)。可参考 [ast-grep 自定义语言文档](https://ast-grep.github.io/advanced/custom-language.html)。
