# Rust 活跃变量求解试验

本目录单独实现已有的函数内活跃变量分析。主包仍然使用 [Python 实现](../../../jstring/liveness.py)，不会隐式导入试验模块或加载动态库。Rust 编译的是分析器，供测的 Java、Python 等文本一直只交给语法解析器。

## 把无法推导与内部故障分开

[typed.rs](typed.rs) 以 `Result<Outcome, Fault>` 表示求解结果。[pilot.py](pilot.py) 的 `observe(symbols, graph)` 返回 `Outcome(state, code, report)`，保留了适配前的结构化状态。`liveness` 只在同口径对照时取报告。

| 类别 | 含义 | 处置 |
|---|---|---|
| `SOLVED` | 对给定图已达不动点。空集合也是有效结论 | 按声明编号读取每个块的集合 |
| `UNSUPPORTED` | 前置分析不完整，或事件不在任何已建模块内 | 保留原始理由和终止码，交还调用者 |
| `EXHAUSTED` | 声明、块、定位工作或迭代预算耗尽 | 记录哪项预算停止了分析 |
| `Err(Fault)` | 协议、索引、范围、边界或内部不变量出错 | 抛出 `SolverFault`，不产生分析结论 |

新增枚举分支时，Rust 的[穷尽匹配](https://doc.rust-lang.org/book/ch06-02-match.html)让遗漏的分支在编译期暴露。前提是显式建模并避免用通配分支吞掉新增情况。[Result](https://doc.rust-lang.org/book/ch09-02-recoverable-errors-with-result.html) 便于向上传递内部故障。类型系统不会检查一条控制流边在语义上该不该存在，也无法证明预算设置合理。前端出现未建模语法时仍需明确返回未决。

两个入口均只接受可信宿主生成的数据。Rust 核心使用安全切片。原生接口要求调用者提供存活、对齐、长度正确、互不重叠的缓冲区，Python 负责分配并持有数组。状态字低 32 位为状态码，高 32 位为实际写入字节数。包装层检查长度、严格递增的变量编号、完整消费和状态一致性。`catch_unwind` 只能截获[会展开栈的 panic](https://doc.rust-lang.org/std/panic/fn.catch_unwind.html)，无法保护错误指针、进程中止或系统资源耗尽。本试验没有把 FFI 作为隔离边界。

## 同批对照

[冻结协议](../live_compare.md)使用六种语法、108 个计时函数、18 个保护函数和 17 个图边界检查。每臂 24 轮累计 6,744 次比对，覆盖新快照的 `Inspector.at_many(facts="flow")`、直接内核、未决原因、预算和输入不变性。三次对照全部一致。次数包含重复查询。同一轮的三臂用同一台 Linux 主机、同一份 0.31 解析和图构造，仅替换活跃变量函数。下表为整批毫秒，中位数 / 最近秩 P95。

| 试验 | 原 Python | 优化 Python | Rust 含跨语言调用 |
|---|---:|---:|---:|
| 首轮，公开接口 | 217.332 / 231.741 | 176.922 / 193.186 | 137.699 / 157.025 |
| 加强协议检查，公开接口 | 219.347 / 235.296 | 181.036 / 227.258 | 147.116 / 161.546 |
| 再检查状态一致性，公开接口 | 225.303 / 251.145 | 183.390 / 202.994 | 154.067 / 178.046 |
| 最终轮，直接内核 | 95.518 / 102.500 | 51.101 / 54.929 | 24.761 / 28.325 |

以最后一轮为主。相对同轮优化 Python，Rust 在完整接口的 24 轮里快了 22 轮，配对比值中位数为 1.17 倍，直接内核为 2.04 倍。短函数整批公开接口中位数仅从 21.105 到 20.872 毫秒。中等规模公开接口 P95 从 65.948 到 66.974 毫秒。计时不含进程启动、模块加载、扫描或 Git。各次试验间的系统负载可能不同，不把跨轮差值归因于某一处代码。

按下文命令在[另一台 Linux 机器复测](../results/live_compare/second-result.json)，Python 3.13.5。原 Python、优化 Python 和最终 Rust 的公开接口中位数分别为 425.155、348.511 和 278.718 毫秒，P95 分别为 442.132、360.057 和 289.789 毫秒。每臂再次通过 6,744 次比对。这次复测用于检查可复现性，未混合两台主机的时钟。

第一台主机的原始记录分为[首轮](../results/live_compare/paired-result.json)、[边界加固](../results/live_compare/checked-result.json)和[最终轮](../results/live_compare/final-result.json)。`initial` 保留早期桥和内核，`checked/pilot.py` 复用当前 Rust 内核。这两份历史桥供审计，不能作为推荐实现。首轮未检查非法前置状态和部分尾随字节，第二轮在异常成功时仍可能访问未初始化的 Python 变量。后续修订补充了结果长度、协议和故障注入检查，保留所有测量。

## 复核和复测

在仓库根目录可离线复核，前两条命令都不加载原生库。完整的 `scaling` 检查还会核对历史适配器的源文件摘要。

```sh
python -B -m unittest discover -s tests -p test_rust_flow_protocol.py
python -B -m evaluation.quality.live_compare verify evaluation/quality/results/live_compare/fixed evaluation/quality/results/live_compare/final
python -B -m evaluation.quality.live_recount evaluation/quality/results/live_compare/final
```

以下是 Linux 上的独立实验。使用与 0.31 兼容且已安装依赖的解释器，Rust 1.95.0，设 `BASE` 为干净的 [0.31 源码目录](https://github.com/OuYang-HX/source-flow/commit/22ff3f318e7bf6c71825e3e524ab03512f9d4ecf) 绝对路径。为确保加载基线，把驱动文件放入只有评测模块的临时目录。选择一个允许使用的 CPU，目的目录不得已存在。

```sh
set -eu
root=$PWD
q=$root/evaluation/quality
work=$(mktemp -d)
mkdir -p "$work/evaluation/quality"
cp "$q"/live_*.py "$work/evaluation/quality/"
touch "$work/evaluation/__init__.py" "$work/evaluation/quality/__init__.py"
cp "$q/rust_flow/pilot.py" "$q/rust_flow/typed.rs" "$work/"
cd "$work"
rustc --edition 2021 -Dwarnings --test typed.rs -o checks
./checks
rustc --edition 2021 -Dwarnings --crate-type cdylib -C opt-level=3 -C panic=unwind -C strip=debuginfo typed.rs -o typed.so
export PYTHONPATH="$BASE" PYTHONHASHSEED=0
taskset -c "$CPU" python -B -m evaluation.quality.live_compare paired "$q/results/live_compare/fixed" rerun \
    --original "$q/results/live_compare/reference" --python "$root/jstring/liveness.py" \
    --rust pilot.py --native typed.so --rust-source typed.rs
python -B -m evaluation.quality.live_compare verify "$q/results/live_compare/fixed" rerun
```

这里 `root` 指 [0.32 的引擎实现](https://github.com/OuYang-HX/source-flow/commit/595d9ca898afcfad4308b941b0d1d38bd2038289) 和对应评测文件齐备的工作树。其他版本的 Python 优化实现可以作新一轮试验，必须同时记录其摘要。原生库和测试可执行文件不随仓库分发。
