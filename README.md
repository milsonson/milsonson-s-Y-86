# Y86-64 模拟器（参考实现：Python）

本仓库提供一个可直接通过评测用例的 Y86-64 指令集模拟器参考实现（`cpu.py`），以及自动化测试脚本与样例程序。

项目来源与背景说明见课程项目页面（请认真阅读）：
- 说明与规范：https://ics-25fall-fdu.github.io/project/project


**目录结构**

```
Y86-64-Simulator/
├─ test/           测试用 .yo 指令/数据镜像
├─ answer/         对应每个测试的期望 JSON 输出
├─ test.py         评测脚本：运行模拟器并比较输出
├─ cpu.py          Python 版本模拟器（已实现）
├─ cpu.h/.cpp      C++ 版本骨架（未实现，仅参考）
└─ README.md       本文档
```


**环境依赖**

- Python 3.8+（参考环境 Python 3.13）
- 无第三方依赖


**快速开始**

- 跑官方评测（顺序解释器，默认行为）：  
  - `python3 test.py --bin "python3 cpu.py"`  
  - 保留中间输出：`python3 test.py --bin "python3 cpu.py" --save_mid`
- 用自己的 C/C++ 可执行文件对拍：  
  - `python3 test.py --bin ./cpu`
- 手动单测（顺序模式）：  
  - `python3 cpu.py < test/prog1.yo`  
  - 带摘要/统计：`python3 cpu.py --mode sequential --stats < test/prog1.yo`
- 手动单测（流水线模式，输出包含流水线寄存器快照）：  
  - `python3 cpu.py --mode pipeline < test/prog1.yo`  
  - 带 CPI 摘要：`python3 cpu.py --mode pipeline --summary < test/prog1.yo`  
  - 轻量输出（不含 MEM）：`python3 cpu.py --mode pipeline --pipeline-no-mem < test/prog1.yo`  
  - 逐周期追踪到 stderr：`python3 cpu.py --mode pipeline --trace < test/prog1.yo`  
  - 退休日志：`python3 cpu.py --mode pipeline --log < test/prog1.yo`  
  - 防止死循环：`python3 cpu.py --mode pipeline --max-cycles 5000 < test/prog1.yo`  
  - 快速反汇编镜像：`python3 cpu.py --disasm < test/prog1.yo`  
  - 收集指令/内存统计：`python3 cpu.py --mode pipeline --stats --summary < test/prog1.yo`


**输入/输出约定**

- 输入：`.yo` 文件（通过 stdin 提供给模拟器）。
  - 每行格式类似：`0x000: 30f20a00000000000000 |  注释`。
  - 模拟器仅解析地址与其后的十六进制字节串（忽略注释与汇编文本）。

- 顺序模式输出：JSON 数组，记录每条指令后的快照（state），字段包括：
  - `PC`：当前 PC（十进制带符号）
  - `REG`：15 个寄存器（`rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14`），带符号展示
  - `CC`：条件码 `{ZF, SF, OF}`
  - `MEM`：非零的 8 字节对齐块，键为十进制地址，值为 64 位带符号数
  - `STAT`：状态码
- 流水线模式输出：默认为周期列表，每个元素形如  
  `{ "cycle": N, "PIPE": {F/D/E/M/W...}, "ARCH": {REG/CC/LAST_PC/STAT/MEM?} }`。  
  - `PIPE` 给出流水线寄存器内容（`predPC/valC/valP/dst*` 等）。  
  - `ARCH` 反映当前架构态；加 `--pipeline-no-mem` 时省略 `MEM`。  
  - `--trace`、`--log`、`--disasm` 的输出全部走 stderr，不影响 stdout JSON。

**摘要与统计（开启 `--summary` 或 `--stats` 时）**

- 顺序模式：输出对象 `{mode:"sequential", states:[...], summary:{steps,last_STAT[,stats]}}`
- 流水线模式：输出对象 `{mode:"pipeline", cycles:[...], summary:{cycles,retired,CPI[,stats]}}`
- `stats` 字段示例：
  - `total`：退休指令数（含 cmov/jXX/访存等）
  - `per_icode`：各 icode 的计数（名称或十六进制）
  - `branch.executed/taken`：条件跳转/条件传送出现次数与命中次数
  - `mem_bytes.read/write`：以字节计的访存量
  - `adr_events`：栈下溢等地址错误次数

评测脚本会读取模拟器输出，与 `answer/` 中对应文件逐项比对。


**状态码（STAT）**

- `1 = AOK`：正常执行
- `2 = HLT`：遇到 `halt`
- `3 = ADR`：地址错误（本实现用于“栈下溢”场景，见下）
- `4 = INS`：非法指令


**内存与寄存器模型**

- 内存按字节寻址，小端序；读 8 字节按低地址为低位拼接。
- 未初始化地址读取到的字节视为 0；每 8 字节对齐块如果整体为 0，不会出现在 `MEM` 导出中。
- 导出时 `MEM` 以 8 字节对齐地址为 key，value 为该 8 字节块的有符号 64 位值。
- 寄存器：共 15 个（见 `REG` 字段），均为 64 位无符号存储，导出时按有符号展示。
- 条件码：`ZF`（零）、`SF`（符号）、`OF`（有符号溢出）。


**指令支持与编码**

实现的 icode/ifun 与 Y86-64 规范一致：

- `0x0` halt
- `0x1` nop
- `0x2` rrmovq/cmovXX（ifun 决定条件：0=无条件，1=le，2=l，3=e，4=ne，5=ge，6=g）
- `0x3` irmovq V, rB（F,rB 后接 8 字节立即数）
- `0x4` rmmovq rA, D(rB)
- `0x5` mrmovq D(rB), rA
- `0x6` OPq rA,rB（ifun：0=add, 1=sub(b-a), 2=and, 3=xor），会设置 CC
- `0x7` jXX dest（ifun 同上条件）
- `0x8` call dest（push 返回地址；详见错误处理）
- `0x9` ret（从栈顶弹出返回地址到 PC）
- `0xA` pushq rA（rsp -= 8; [rsp] = rA）
- `0xB` popq rA（rA = [rsp]; rsp += 8）

算术/逻辑的 CC 更新遵循两数补码规则：
- `ZF=1` 当结果为 0；`SF=1` 当结果为负；`OF` 仅对 add/sub 可能为 1。


**执行与快照时机**

- 每执行完一条指令（含 `halt`）后都会导出一次快照。
- `halt`：将 `STAT` 置为 2，PC 停在本条指令上，导出快照后终止执行。


**错误与边界处理（与答案对齐的细节）**

- 栈下溢判定：当执行 `pushq` 或 `call` 需要将 `rsp` 下移 8 字节且结果为负数时：
  - 先更新 `rsp = rsp - 8`（成为负数），不写入任何内存；
  - 设置 `STAT = 3 (ADR)`；
  - PC 保持在当前故障指令地址；
  - 立即导出快照并停止执行。
- 其他内存读取越界：读未写入的地址返回 0；本项目用例不需要额外的地址检查。
- 非法指令：置 `STAT = 4 (INS)`，导出快照并停止。


**测试方法**

1) 运行全部测试：
   - `python3 test.py --bin "python3 cpu.py"`

2) 保留中间输出（便于排查差异）：
   - `python3 test.py --bin "python3 cpu.py" --save_mid`
   - 比较 `temp_answer/` 与 `answer/` 差异（脚本会打印详细 diff）。

**命令行选项（均向后兼容评测接口）**

- `--mode {sequential,pipeline}`：选择执行模型，默认 sequential（与答案格式一致）。
- `--summary`：输出被封装为对象并带摘要。顺序模式摘要含 `steps/last_STAT`，流水线摘要含 `cycles/retired/CPI`。
- `--stats`：收集指令/分支/内存统计（自动开启 `--summary`）。
- `--max-cycles`：流水线最多运行的周期数（防死循环）。
- `--trace`：流水线每周期摘要输出到 stderr（stdout 仍是 JSON）。
- `--log`：顺序模式输出每步日志；流水线模式输出退休日志（可与 `--trace` 叠加）。
- `--pipeline-no-mem`：流水线快照中省略 MEM，减小体积。
- `--disasm`：执行前在 stderr 打印一次简易反汇编，便于确认镜像。

示例（`< test/prog1.yo` 代表从文件喂入镜像）：

  - 顺序执行（评测同款）：`python3 cpu.py < test/prog1.yo`
  - 顺序模式 + 摘要/统计：`python3 cpu.py --mode sequential --stats < test/prog1.yo`
  - 流水线周期快照：`python3 cpu.py --mode pipeline < test/prog1.yo`
  - 流水线 + CPI 摘要：`python3 cpu.py --mode pipeline --summary < test/prog1.yo`
  - 轻量流水线输出：`python3 cpu.py --mode pipeline --pipeline-no-mem < test/prog1.yo`
  - 逐周期追踪（stderr）：`python3 cpu.py --mode pipeline --trace < test/prog1.yo`
  - 退休日志：`python3 cpu.py --mode pipeline --log < test/prog1.yo`
  - 限制周期：`python3 cpu.py --mode pipeline --max-cycles 5000 < test/prog1.yo`
  - 快速反汇编：`python3 cpu.py --disasm < test/prog1.yo`

组合使用也可以，比如 `--mode pipeline --summary --stats --pipeline-no-mem`。


**调试提示**

- 快速确认镜像：`--disasm`（stderr 展示解码出的指令、寄存器字段与立即数）。
- 观察流水线冒险：`--trace`（周期级别）或 `--log`（退休日志）。
- 与答案逐步对拍：`python3 test.py --bin "python3 cpu.py" --save_mid` 后比较 `temp_answer/` 与 `answer/`。


**实现说明（cpu.py）**

- 模块划分：
  - `Memory`：字节级内存，提供读写 u8/u64 与导出 8 字节对齐块。
  - `Simulator`：寄存器、PC、CC 与 `step()` 单步解释执行。
  - `PipelineSimulator`：五级流水线执行模型（含转发、load-use 阻塞、分支预测为“总是跳转”）。
  - `parse_yo()`：解析 `.yo` 文本到内存（仅读取地址与十六进制字节）。
  - 辅助：`StatsCollector` 用于收集指令/分支/内存统计；`dump_disasm` 提供简易反汇编。

- 关键行为：
  - 小端读写；
  - 跳转/条件移动使用标准条件码语义；
  - OPq 设置 CC；
  - `call/push` 的栈下溢触发 ADR，行为与标准答案一致。
  - 流水线：总是假定跳转/调用命中目标；支持转发、load-use 气泡、ret 优先改写 PC；ADR/INS/HLT 会在 M/W 阶段冒泡。


**常见问题（FAQ）**

- Q: 为什么 `MEM` 的键是十进制数？
  - A: 为了便于比较，导出的地址为十进制、且 8 字节对齐。
- Q: 为什么有些负地址在调试输出里看起来像很大的正数？
  - A: 内部以无符号 64 位存储，导出时对数值使用有符号显示。但键（地址）始终是非负十进制对齐地址。
- Q: 可以用 C++ 实现吗？
  - A: 可以。测试脚本接受可执行文件路径：`python3 test.py --bin ./cpu`。本仓库的 `cpu.cpp/cpu.h` 仅提供骨架。


**扩展方向**

- 补全异常与地址检查策略；
- 支持更多指令或流水线模拟；
- 增加指令统计与调试可视化；
- 输出更详细的执行日志。


**致谢**

- 课程项目与用例来自课程页面（见开头链接）。本实现仅为参考，供学习与对拍使用。
