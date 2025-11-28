# index.html - Y86-64模拟器可视化界面使用说明

## 文档目录
- [项目概述](#项目概述)
- [核心功能](#核心功能)
- [快速开始](#快速开始)
- [详细实现说明](#详细实现说明)
- [使用教程](#使用教程)
- [技术架构](#技术架构)
- [常见问题](#常见问题)
- [代码示例](#代码示例)

---

## 项目概述

### 简介
`index.html` 是一个完全独立的单文件Web应用，实现了Y86-64指令集架构的完整可视化模拟器。该文件包含约4700行代码，集成了HTML结构、CSS样式和JavaScript逻辑，无需任何外部依赖即可运行。

### 特点
- **零依赖**: 纯HTML+CSS+JavaScript，无需框架或库
- **双模式**: 支持顺序执行和5级流水线执行
- **实时可视化**: 寄存器、内存、条件码、流水线状态
- **内置汇编器**: 可将Y86-64汇编代码编译为机器码
- **丰富测试**: 23个预设测试用例，涵盖基础到复杂算法
- **教学友好**: 详细的指令参考和语法对比

### 技术栈
- **HTML5**: 语义化结构
- **CSS3**: Grid布局、Flexbox、动画、暗色主题
- **JavaScript ES6+**: 类、BigInt、模块化设计

---

## 核心功能

### 1. 双模式模拟器

#### 顺序执行模式（Sequential Mode）
- 按照Fetch-Decode-Execute-Memory-Writeback顺序逐条执行
- 每步保存完整CPU状态快照
- 适合教学演示和单步调试

**关键代码位置**: 第3109-3297行 `Simulator类`

#### 流水线模式（Pipeline Mode）
- 5级流水线: F(Fetch) → D(Decode) → E(Execute) → M(Memory) → W(Writeback)
- 自动处理数据冒险、控制冒险
- 实现数据前递、分支预测、冒险检测

**关键代码位置**: 第3299-3587行 `PipelineSimulator类`

**流水线特性**:
- **数据前递**: E/M/W阶段结果前递到D阶段
- **Load-Use冒险**: 自动插入气泡（bubble）
- **分支预测**: 预测跳转策略（predict-taken）
- **返回冒险**: ret指令导致流水线暂停

### 2. 实时可视化组件

#### 寄存器显示
- 15个通用寄存器（%rax - %r14）
- 实时更新，修改时红色边框高亮
- 显示有符号十进制值

**DOM位置**: 第1098-1102行（HTML）
**更新逻辑**: 第3748-3763行（updateDisplay函数）

#### 条件码显示
- ZF（零标志）、SF（符号标志）、OF（溢出标志）
- 圆形图标，激活时高亮
- 只有OPq指令会修改

**DOM位置**: 第1107-1122行
**设置逻辑**: 第3128-3142行（setCC方法）

#### 内存视图
- 按8字节对齐显示
- 区分指令段和数据段
- 显示地址、字节码、解释

**DOM位置**: 第1126-1144行
**更新逻辑**: 第3786-3833行

#### 流水线寄存器
- F/D/E/M/W五个阶段的详细状态
- 实时显示icode、寄存器ID、数值
- 激活阶段高亮显示

**DOM位置**: 第990-1094行
**更新逻辑**: 第4086-4135行（updatePipelineDisplay函数）

### 3. 代码编辑器

#### .yo格式加载器
- 支持标准.yo格式（地址:字节码|汇编）
- 自动解析并加载到内存
- 支持注释行

**解析器位置**: 第3589-3611行（parseYo函数）

**格式示例**:
```
0x000: 30f20a00000000000000 |   irmovq $10,%rdx
0x00a: 30f00300000000000000 |   irmovq  $3,%rax
0x014: 6020                 |   addq %rdx,%rax
0x016: 00                   |   halt
```

#### 反汇编器
- 自动反汇编内存中的指令
- 高亮当前执行位置
- 流水线模式用颜色标记各阶段

**反汇编器位置**: 第3613-3667行（disassemble函数）
**显示更新**: 第3873-3937行（updateDisasm函数）

### 4. 自定义汇编器

#### Y86Assembler类
完整的Y86-64汇编器实现，支持：
- 所有Y86-64指令
- 标签定义和引用
- .quad数据定义
- 注释支持

**汇编器位置**: 第4272-4562行

**两遍扫描算法**:
1. **第一遍**: 收集标签，计算每条指令地址
2. **第二遍**: 编码指令，解析标签引用，生成字节码

**支持的语法**:
```asm
# 注释
label:              # 标签定义
irmovq $10, %rax    # 立即数传送
jmp label           # 跳转到标签
.quad 100           # 定义8字节数据
```

### 5. 测试用例系统

#### 预设测试（23个）
**位置**: 第2328-2901行（TEST_CASES数组）

**分类**:
- **基础测试** (prog1-5): 不同nop填充，测试冒险
- **指令测试**: j-cc, pushtest, poptest, call-ret, cmov, memory
- **算法测试** (带★标记):
  - fibonacci: 斐波那契数列
  - factorial: 阶乘（循环加法实现乘法）
  - find-max: 数组最大值
  - bubble-sort: 冒泡排序
  - multiply: 乘法（循环加法）
  - abs-value: 绝对值（cmov实现）
  - countdown: 倒计时循环
  - alu-demo: ALU操作演示
  - cmov-all: 所有条件传送
  - stack-demo: 栈操作演示
  - memory-copy: 内存复制

#### 自定义测试
- 保存到localStorage持久化
- 测试名称、描述、代码
- 可加载、删除、修改

**功能位置**: 第4602-4726行

---

## 快速开始

### 方法1: 直接打开（最简单）
1. 双击 `index.html` 文件
2. 浏览器自动打开（推荐Chrome/Firefox/Edge）
3. 无需安装任何依赖

### 方法2: 本地服务器（推荐）
适用于需要更好调试体验的情况

```bash
# Python 3
cd code-孙崇文-刘家祺
python -m http.server 8000

# 访问 http://localhost:8000/index.html
```

### 第一次使用
1. 打开后默认在**Overview**页面
2. 点击**Simulator**进入模拟器
3. 代码框中已有默认示例（prog1）
4. 点击**Run**按钮执行
5. 拖动时间轴查看每一步状态

---

## 详细实现说明

### 核心类设计

#### 1. Memory类（内存模型）
**位置**: 第2903-3082行

```javascript
class Memory {
  constructor() {
    this.bytes = new Map();  // 稀疏存储
  }
}
```

**关键方法**:
- `loadByte(addr, b)`: 加载单字节
- `readU64(addr)`: 读取8字节（小端序）
- `writeU64(addr, val)`: 写入8字节
- `dumpChunks()`: 导出8字节对齐内存块
- `dumpByInstructions(entries)`: 按指令边界导出（区分指令/数据）

**设计特点**:
- 使用Map稀疏存储，只存非零字节
- 小端序（Little-Endian）
- 支持按指令边界智能分割

#### 2. Simulator类（顺序模拟器）
**位置**: 第3109-3297行

```javascript
class Simulator {
  constructor(mem) {
    this.reg = new Array(15).fill(0n);  // 15个64位寄存器
    this.PC = 0n;
    this.ZF = 1, this.SF = 0, this.OF = 0;
    this.STAT = STAT_AOK;
    this.mem = mem;
  }

  step(states) {
    // 执行一条指令
    // 返回 {continue: boolean, meta: {...}}
  }
}
```

**执行流程**:
1. **Fetch**: 从PC读取指令，解析icode/ifun
2. **Decode**: 提取操作数（rA/rB/valC）
3. **Execute**: 执行ALU运算或条件判断
4. **Memory**: 内存读写（如需要）
5. **Writeback**: 更新寄存器
6. **PC Update**: 更新程序计数器

**关键实现细节**:
```javascript
// 条件码设置（支持有符号溢出检测）
setCC(op, a, b, r) {
  const sa = toS64(a), sb = toS64(b), sr = toS64(r);

  // 加法溢出: 同号相加得异号
  if (op === 0) {  // addq
    this.OF = ((sa>=0 && sb>=0 && sr<0) ||
               (sa<0 && sb<0 && sr>=0)) ? 1 : 0;
  }
  // 减法溢出: 正-负=负 或 负-正=正
  else if (op === 1) {  // subq
    this.OF = ((sb>=0 && sa<0 && sr<0) ||
               (sb<0 && sa>=0 && sr>=0)) ? 1 : 0;
  }

  this.ZF = (toU64(r) === 0n) ? 1 : 0;
  this.SF = (sr < 0n) ? 1 : 0;
}
```

#### 3. PipelineSimulator类（流水线模拟器）
**位置**: 第3299-3587行

```javascript
class PipelineSimulator {
  constructor(mem) {
    // 流水线寄存器
    this.F = { predPC: 0 };
    this.D = { stat, icode, ifun, rA, rB, valC, valP, pc };
    this.E = { stat, icode, ifun, valC, valA, valB, dstE, dstM, pc };
    this.M = { stat, icode, Cnd, valE, valA, dstE, dstM, pc };
    this.W = { stat, icode, valE, valM, dstE, dstM, pc };
  }
}
```

**流水线阶段实现**:

##### Fetch阶段（第3363-3391行）
```javascript
fetchStage() {
  const pc = this.selectPC();  // PC选择逻辑
  const byte0 = this.mem.readU8(pc);
  const icode = (byte0 >> 4) & 0xF;
  const ifun = byte0 & 0xF;

  // 根据指令类型确定长度
  const needRegids = [I_RRMOVQ, I_IRMOVQ, ...].includes(icode);
  const needValC = [I_IRMOVQ, I_RMMOVQ, ...].includes(icode);

  // 计算valP和predPC
  const valP = cursor;
  const predPC = [I_JXX, I_CALL].includes(icode) ? valC : valP;

  return { stat, icode, ifun, rA, rB, valC, valP, predPC, pc };
}
```

##### Decode阶段（第3426-3435行）
```javascript
decodeStage(e_out) {
  const srcA = this._srcA(icode, rA);
  const srcB = this._srcB(icode, rB);

  // 数据前递
  const valA = [I_CALL, I_JXX].includes(icode)
    ? BigInt(valP)
    : this._forward(srcA, e_out);  // 从E/M/W前递
  const valB = this._forward(srcB, e_out);

  return { stat, icode, ifun, valC, valA, valB, dstE, dstM, srcA, srcB, pc };
}
```

**数据前递逻辑**（第3416-3424行）:
```javascript
_forward(regId, e_out) {
  if (regId === RNONE) return 0n;
  // 优先级: E > M.dstM > M.dstE > W.dstM > W.dstE > 寄存器
  if (regId === e_out.dstE) return e_out.valE;
  if (regId === this.M.dstM) return this.m_valM;
  if (regId === this.M.dstE) return this.M.valE;
  if (regId === this.W.dstM) return this.W.valM;
  if (regId === this.W.dstE) return this.W.valE;
  return this.getReg(regId);
}
```

##### Execute阶段（第3454-3481行）
```javascript
executeStage() {
  // ALU操作数选择
  let aluA, aluB;
  if ([I_RRMOVQ, I_OPQ].includes(icode)) aluA = valA;
  else if ([I_IRMOVQ, I_RMMOVQ, I_MRMOVQ].includes(icode)) aluA = valC;
  else if ([I_CALL, I_PUSHQ].includes(icode)) aluA = -8n;
  else if ([I_RET, I_POPQ].includes(icode)) aluA = 8n;

  // ALU运算
  const valE = this._alu(alufun, aluA, aluB);

  // 条件评估
  let Cnd = condHolds(ifun, this.ZF, this.SF, this.OF);

  // cmov的dstE取决于条件
  let dstE = origDstE;
  if (icode === I_RRMOVQ && !Cnd) dstE = RNONE;

  // 设置条件码（仅OPq且无异常）
  if (icode === I_OPQ && this.M.stat === STAT_AOK && this.W.stat === STAT_AOK) {
    this._setCC(ifun, aluA, aluB, valE);
  }

  return { stat, icode, ifun, Cnd, valE, valA, dstE, dstM, pc };
}
```

##### 冒险检测和控制（第3519-3558行）
```javascript
step(timeline) {
  // 执行各阶段
  this.writebackStage();
  const m_out = this.memoryStage();
  const e_out = this.executeStage();
  const d_out = this.decodeStage(e_out);
  const f_out = this.fetchStage();

  // 冒险检测
  const loadUse = [I_MRMOVQ, I_POPQ].includes(this.E.icode) &&
                  [d_out.srcA, d_out.srcB].includes(this.E.dstM);
  const retInPipe = [this.D.icode, this.E.icode, this.M.icode].includes(I_RET);
  const mispred = this.E.icode === I_JXX && !e_out.Cnd;

  // 控制信号
  const F_stall = loadUse || retInPipe;
  const D_stall = loadUse;
  const D_bubble = !loadUse && (mispred || retInPipe);
  const E_bubble = mispred || loadUse;
  const M_bubble = [STAT_ADR, STAT_INS, STAT_HLT].includes(this.m_stat) ||
                   [STAT_ADR, STAT_INS, STAT_HLT].includes(this.W.stat);

  // 更新流水线寄存器
  if (!F_stall) this.F.predPC = f_out.predPC;
  if (D_bubble) this.D = this._bubbleD();
  else if (!D_stall) this.D = { ...f_out };
  if (E_bubble) this.E = this._bubbleE();
  else this.E = { ...d_out };
  // ... M, W更新
}
```

**冒险类型总结**:

| 冒险 | 检测条件 | 处理 | 影响周期 |
|-----|---------|------|---------|
| Load-Use | E阶段是mrmovq/popq且其dstM被D阶段需要 | F暂停, D暂停, E气泡 | +1 |
| 分支预测错误 | E阶段jXX且条件不满足 | E气泡 | +2 |
| ret指令 | ret在D/E/M任一阶段 | F暂停, D气泡 | +3 |

#### 4. Y86Assembler类（汇编器）
**位置**: 第4272-4562行

```javascript
class Y86Assembler {
  assemble(code) {
    // Pass 1: 收集标签
    let pc = 0;
    for (let line of code.split('\n')) {
      if (line.endsWith(':')) {
        this.labels[label] = pc;
      } else {
        const instr = this.parseInstruction(line);
        this.lines.push(instr);
        pc += instr.size;
      }
    }

    // Pass 2: 编码指令
    for (const line of this.lines) {
      const bytes = this.encodeInstruction(line);
      output.push({ pc: line.pc, bytes, text: line.original });
    }

    return output;
  }
}
```

**指令解析示例**（第4390-4496行）:
```javascript
parseInstruction(line) {
  const opcode = parts[0].toLowerCase();

  // 双操作数指令
  if (['addq', 'subq', 'andq', 'xorq'].includes(opcode)) {
    const [rA, rB] = ops.split(',');
    return {
      type: 'instr', opcode, icode: 0x6,
      ifun: {'addq':0, 'subq':1, 'andq':2, 'xorq':3}[opcode],
      rA: this.parseRegister(rA),
      rB: this.parseRegister(rB),
      size: 2
    };
  }

  // 立即数指令
  if (opcode === 'irmovq') {
    const [imm, rB] = ops.split(',');
    return {
      type: 'instr', opcode, icode: 0x3, ifun: 0,
      rA: 0xF, rB: this.parseRegister(rB),
      valC: this.parseImmediate(imm), size: 10
    };
  }

  // 内存指令
  if (opcode === 'mrmovq') {
    const [mem, rA] = ops.split(',');
    const { disp, rB } = this.parseMemory(mem);  // 解析D(%rB)
    return {
      type: 'instr', opcode, icode: 0x5, ifun: 0,
      rA: this.parseRegister(rA), rB,
      valC: disp, size: 10
    };
  }

  // 跳转指令
  if (['jmp', 'jle', 'jl', 'je', 'jne', 'jge', 'jg'].includes(opcode)) {
    return {
      type: 'instr', opcode, icode: 0x7,
      ifun: {'jmp':0, 'jle':1, 'jl':2, 'je':3, 'jne':4, 'jge':5, 'jg':6}[opcode],
      label: ops.trim(), size: 9
    };
  }
}
```

### UI交互流程

#### 执行流程（第3939-4013行）
```javascript
function runSimulation() {
  const code = codeInput.value;
  const mem = parseYo(code);  // 解析.yo格式

  // 创建模拟器
  if (currentMode === 'pipeline') {
    simulator = new PipelineSimulator(mem);
  } else {
    simulator = new Simulator(mem);
  }

  states = [];
  execLog = [];

  // 反汇编
  updateDisasm(mem);

  // 运行到halt
  let stepCount = 0;
  while (stepCount < 10000) {
    const result = simulator.step(states);
    execLog.push({ step: stepCount, pc: result.meta.pc, ... });
    stepCount++;
    if (!result.continue) break;
  }

  // 更新UI
  updateDisplay(states[states.length - 1]);
  updateExecLog();
}
```

#### 时间轴控制（第4254-4264行）
```javascript
timelineSlider.addEventListener('input', () => {
  currentStep = parseInt(timelineSlider.value);
  currentStepSpan.textContent = currentStep + 1;

  // 恢复到该步的状态
  if (states[currentStep]) {
    updateDisplay(states[currentStep]);
    if (currentMode === 'pipeline') {
      updatePipelineDisplay(states[currentStep]);
    }
  }
});
```

### 样式设计

#### CSS变量（第8-20行）
```css
:root {
  --bg-dark: #1a1a2e;        /* 深蓝背景 */
  --bg-card: #16213e;        /* 卡片背景 */
  --bg-input: #0f3460;       /* 输入框背景 */
  --accent: #e94560;         /* 强调色（粉红） */
  --accent-light: #ff6b6b;   /* 浅强调色 */
  --text-primary: #eee;      /* 主文本 */
  --text-secondary: #aaa;    /* 次级文本 */
  --success: #4ecca3;        /* 成功色（绿） */
  --warning: #ffc107;        /* 警告色（黄） */
  --info: #17a2b8;           /* 信息色（青） */
  --border-radius: 12px;     /* 圆角 */
}
```

#### 流水线颜色编码（第558-587行）
```css
.disasm-line.stage-F {
  background: rgba(100, 149, 237, 0.25);  /* 蓝色 - Fetch */
  border-left: 3px solid #6495ED;
}
.disasm-line.stage-D {
  background: rgba(147, 112, 219, 0.25);  /* 紫色 - Decode */
  border-left: 3px solid #9370DB;
}
.disasm-line.stage-E {
  background: rgba(255, 165, 0, 0.25);    /* 橙色 - Execute */
  border-left: 3px solid #FFA500;
}
.disasm-line.stage-M {
  background: rgba(50, 205, 50, 0.25);    /* 绿色 - Memory */
  border-left: 3px solid #32CD32;
}
.disasm-line.stage-W {
  background: rgba(233, 69, 96, 0.25);    /* 红色 - Writeback */
  border-left: 3px solid var(--accent);
}
```

#### 响应式设计（第748-771行）
```css
@media (max-width: 768px) {
  .navbar-content {
    flex-direction: column;
    gap: 1rem;
  }

  .editor-container {
    grid-template-columns: 1fr;  /* 单列布局 */
  }

  .pipeline {
    flex-direction: column;  /* 流水线垂直排列 */
    min-width: unset;
  }
}
```

---

## 使用教程

### 基础操作

#### 1. 运行预设测试
```
1. 点击顶部导航栏的 "Test Cases"
2. 在测试列表中选择一个测试（如 prog1）
3. 自动跳转到Simulator页面
4. 点击 "Run" 按钮执行
5. 观察右侧状态面板的变化
6. 拖动时间轴滑块查看每一步
```

#### 2. 单步调试
```
1. 加载测试用例或输入代码
2. 点击 "Step" 按钮（而非Run）
3. 每次点击执行一条指令（Sequential）或一个周期（Pipeline）
4. 观察寄存器值变化（修改时会红色高亮）
5. 查看反汇编窗口的高亮位置
6. 继续点击Step直到halt
```

#### 3. 切换模式
```
Sequential模式:
- 适合理解指令执行过程
- 每步执行一条完整指令
- PC按指令边界移动

Pipeline模式:
- 适合学习流水线原理
- 每步执行一个时钟周期
- 可观察5个阶段并行执行
- 注意气泡（bubble）和暂停（stall）
```

### 高级操作

#### 编写自定义程序

**步骤**:
```
1. 点击 "Custom Code" 标签页
2. 在左侧编辑器输入Y86-64汇编代码:

   # 示例: 计算阶乘
   irmovq $5, %rax      # n = 5
   irmovq $1, %rcx      # result = 1
   irmovq $1, %rdx      # decrement = 1

   loop:
   andq %rax, %rax      # check if n == 0
   je done
   # 这里需要乘法，但Y86没有乘法指令
   # 用循环加法实现...

   done:
   halt

3. 点击 "生成.yo文件" 按钮
4. 检查右侧输出是否正确
5. （可选）填写测试名称和描述，点击 "保存到测试列表"
6. 点击 "加载到模拟器" 开始调试
```

**常见错误**:
```asm
# 错误示例
irmovq 10, %rax        # 错误: 缺少$
irmovq $10, rax        # 错误: 缺少%
addq %rax %rbx         # 错误: 缺少逗号
mrmovq %rax, 8(%rbx)   # 错误: 操作数顺序反了

# 正确示例
irmovq $10, %rax       # 正确
addq %rax, %rbx        # 正确
mrmovq 8(%rbx), %rax   # 正确
```

#### 分析流水线冒险

**Load-Use冒险示例**:
```asm
# prog5测试用例
irmovq $128, %rdx
irmovq $3, %rcx
rmmovq %rcx, 0(%rdx)    # 写内存
irmovq $10, %rbx
mrmovq 0(%rdx), %rax    # Load: E阶段完成后才知道%rax值
addq %rbx, %rax         # Use: D阶段就需要%rax值
halt
```

**观察方法**:
```
1. 切换到Pipeline模式
2. 加载prog5
3. 点击Step多次
4. 观察反汇编窗口：
   - mrmovq指令到达E阶段时
   - addq指令在D阶段会插入气泡（显示为nop）
   - 这就是Load-Use冒险的自动处理
5. 查看流水线寄存器面板，E阶段会变成bubble
```

**分支预测错误示例**:
```asm
# j-cc测试用例
irmovq $-32, %rax
irmovq $64, %rdx
subq %rdx, %rax         # rax = -32 - 64 = -96 (ZF=0)
je target               # 预测跳转，但实际不跳转
nop                     # 这条会被squash
halt                    # 这条也会被squash

target:
addq %rsi, %rdx
halt
```

**观察方法**:
```
1. Pipeline模式加载j-cc
2. Step执行到je指令
3. 观察je指令在E阶段时：
   - F和D阶段已经取了target后的指令
   - E阶段发现条件不满足（Cnd=F）
   - D和E阶段插入气泡
   - PC恢复到fall-through地址
```

### 查看内存布局

**理解内存显示**:
```
地址栏格式: 0x000 8B
           ^^^^^ ^^
           地址  长度

字节码栏: 30 f2 0a 00 00 00 00 00 00 00
         小端序，最低位在前

内容栏: [INSTR] irmovq $10, %rdx
        [DATA]  10 (0xa)
```

**数据段示例**（find-max测试）:
```
内存0x100-0x128存储数组:
0x100: 03 00 00 00 00 00 00 00  [DATA] 3
0x108: 07 00 00 00 00 00 00 00  [DATA] 7
0x110: 02 00 00 00 00 00 00 00  [DATA] 2
0x118: 09 00 00 00 00 00 00 00  [DATA] 9  <- 最大值
0x120: 01 00 00 00 00 00 00 00  [DATA] 1
0x128: 08 00 00 00 00 00 00 00  [DATA] 8
```

---

## 技术架构

### 整体架构图

```
┌─────────────────────────────────────────────────┐
│              index.html (单文件)                 │
├─────────────────────────────────────────────────┤
│  HTML (结构)                                     │
│  ├─ 导航栏                                       │
│  ├─ Overview页面                                 │
│  ├─ Simulator页面                                │
│  │  ├─ 代码编辑器                                │
│  │  ├─ 反汇编窗口                                │
│  │  ├─ 执行控制                                  │
│  │  ├─ 流水线图                                  │
│  │  ├─ 寄存器面板                                │
│  │  ├─ 条件码                                    │
│  │  ├─ 内存表格                                  │
│  │  └─ 执行日志                                  │
│  ├─ Instructions页面                             │
│  ├─ Syntax Comparison页面                        │
│  ├─ Architecture页面                             │
│  ├─ Test Cases页面                               │
│  └─ Custom Code页面                              │
├─────────────────────────────────────────────────┤
│  CSS (样式)                                      │
│  ├─ 暗色主题                                     │
│  ├─ Grid/Flexbox布局                            │
│  ├─ 流水线颜色编码                               │
│  ├─ 动画效果                                     │
│  └─ 响应式设计                                   │
├─────────────────────────────────────────────────┤
│  JavaScript (逻辑)                               │
│  ├─ 核心类                                       │
│  │  ├─ Memory (内存模型)                         │
│  │  ├─ Simulator (顺序模拟器)                    │
│  │  ├─ PipelineSimulator (流水线模拟器)          │
│  │  └─ Y86Assembler (汇编器)                     │
│  ├─ 工具函数                                     │
│  │  ├─ parseYo (.yo解析)                         │
│  │  ├─ disassemble (反汇编)                      │
│  │  ├─ toS64/toU64 (类型转换)                    │
│  │  └─ condHolds (条件判断)                      │
│  ├─ UI控制                                       │
│  │  ├─ initRegisters                             │
│  │  ├─ initTestCases                             │
│  │  ├─ updateDisplay                             │
│  │  ├─ updatePipelineDisplay                     │
│  │  └─ updateExecLog                             │
│  └─ 事件处理                                     │
│     ├─ 导航切换                                  │
│     ├─ 模式切换                                  │
│     ├─ 执行控制 (Run/Step/Reset)                 │
│     └─ 时间轴滑块                                │
└─────────────────────────────────────────────────┘
```

### 数据流图

```
用户输入 → parseYo → Memory对象
                        ↓
                   Simulator/PipelineSimulator
                        ↓
                   执行指令 → states数组（状态快照）
                        ↓
                   updateDisplay → DOM更新
                        ↓
                   浏览器渲染
```

### 状态快照结构

**顺序模式状态**:
```javascript
{
  PC: 0,                    // 程序计数器
  STAT: 1,                  // 状态码 (AOK/HLT/ADR/INS)
  REG: {                    // 寄存器
    rax: 0, rcx: 0, ...
  },
  CC: {                     // 条件码
    ZF: 1, SF: 0, OF: 0
  },
  MEM: {                    // 内存（8字节对齐）
    0: 0, 8: 100, ...
  }
}
```

**流水线模式状态**:
```javascript
{
  cycle: 1,                 // 周期数
  PIPE: {                   // 流水线寄存器
    F: { predPC: 0 },
    D: { stat, icode, ifun, rA, rB, valC, valP, pc },
    E: { stat, icode, ifun, valC, valA, valB, dstE, dstM, pc },
    M: { stat, icode, Cnd, valE, valA, dstE, dstM, pc },
    W: { stat, icode, valE, valM, dstE, dstM, pc }
  },
  ARCH: {                   // 架构状态（最终结果）
    STAT: 1,
    REG: { ... },
    CC: { ... },
    PC: 0
  },
  // 兼容顺序模式的字段
  PC, STAT, REG, CC, MEM
}
```

---

## 常见问题

### Q1: 为什么寄存器值显示为负数？
**A**: Y86-64寄存器内部存储**无符号64位整数**（0 - 2^64-1），但UI显示为**有符号整数**（-2^63 - 2^63-1）。

**示例**:
```
内部存储: 0xFFFFFFFFFFFFFFFF (无符号)
显示值:   -1                   (有符号)

内部存储: 0x8000000000000000
显示值:   -9223372036854775808 (MIN_INT64)
```

**转换逻辑**（第3089-3095行）:
```javascript
function toS64(x) {
  x = toU64(x);
  if (x >= (1n << 63n)) {  // 最高位=1
    return x - (1n << 64n);  // 转为负数
  }
  return x;
}
```

### Q2: 流水线模式结果与顺序模式不同？
**A**: **最终结果应该相同**，但过程不同：

| 差异点 | 顺序模式 | 流水线模式 |
|-------|---------|-----------|
| 计数单位 | 指令数 | 时钟周期数 |
| 执行时间 | N条指令 | N+4周期（填充+排空） |
| 中间状态 | 每条指令后状态 | 每个周期后状态 |
| 冒险处理 | 无 | 自动插入气泡/暂停 |

**验证方法**:
```
1. Sequential模式运行prog1，记录最终寄存器值
2. Pipeline模式运行prog1，记录最终寄存器值
3. 两者应完全相同（rax=13）
4. 但步数不同：Sequential=7步，Pipeline=11周期
```

### Q3: 自定义代码编译失败常见原因？

**错误1: 寄存器格式错误**
```asm
irmovq $10, rax     # 错误: 缺少%
irmovq $10, %r15    # 错误: Y86-64没有%r15
irmovq $10, %eax    # 错误: 只支持64位（%rax）
```

**错误2: 立即数格式错误**
```asm
irmovq 10, %rax     # 错误: 缺少$
irmovq #10, %rax    # 错误: 应该是$不是#
```

**错误3: 内存寻址错误**
```asm
mrmovq %rax, 8(%rbx)      # 错误: 操作数顺序反了
mrmovq 8[%rbx], %rax      # 错误: 应该是()不是[]
mrmovq (%rbx, %rcx), %rax # 错误: 不支持双寄存器寻址
```

**错误4: 标签错误**
```asm
jmp myLabel         # 错误: 标签未定义
my label:           # 错误: 标签中有空格
myLabel             # 错误: 标签定义缺少冒号
```

### Q4: 如何理解条件码的设置？

**条件码只在OPq指令后设置**（addq/subq/andq/xorq）

**示例1: 加法**
```asm
irmovq $5, %rax
irmovq $3, %rbx
addq %rbx, %rax     # rax = 8
# 结果: ZF=0 (非零), SF=0 (正数), OF=0 (无溢出)
```

**示例2: 减法为零**
```asm
irmovq $5, %rax
irmovq $5, %rbx
subq %rbx, %rax     # rax = 0
# 结果: ZF=1 (零), SF=0, OF=0
```

**示例3: 减法为负**
```asm
irmovq $3, %rax
irmovq $5, %rbx
subq %rbx, %rax     # rax = -2
# 结果: ZF=0, SF=1 (负数), OF=0
```

**示例4: 溢出**
```asm
irmovq $0x7FFFFFFFFFFFFFFF, %rax  # MAX_INT64
irmovq $1, %rbx
addq %rbx, %rax     # 正+正=负，溢出！
# 结果: ZF=0, SF=1 (结果为负), OF=1 (溢出)
```

**条件跳转使用CC**:
```asm
subq %rbx, %rax     # 设置CC
je equal            # ZF=1时跳转
jl less             # SF^OF=1时跳转
jle lesseq          # (SF^OF)|ZF=1时跳转
```

### Q5: 如何保存和分享自定义测试？

**保存到浏览器**:
```
1. Custom Code页面编写代码
2. 点击 "生成.yo文件"
3. 填写测试名称（如 "my-factorial"）
4. 填写描述（如 "计算5的阶乘"）
5. 点击 "保存到测试列表"
6. 数据存储在localStorage，下次打开仍可用
```

**导出分享**:
```
方法1: 复制.yo格式代码
- 生成.yo后，复制右侧输出框的内容
- 发送给他人，粘贴到Simulator的代码框即可运行

方法2: 复制汇编源码
- 直接复制左侧汇编代码
- 他人在Custom Code页面粘贴，点击 "生成.yo文件"
```

**删除测试**:
```
1. 在Custom Code页面下方的 "已保存的自定义测试" 列表
2. 找到要删除的测试
3. 点击右侧 "删除" 按钮
4. 确认删除
```

### Q6: 流水线图如何阅读？

**反汇编窗口颜色**:
```
蓝色边框  = F阶段正在取这条指令
紫色边框  = D阶段正在译码这条指令
橙色边框  = E阶段正在执行这条指令
绿色边框  = M阶段正在访存这条指令
红色边框  = W阶段正在写回这条指令
```

**理想情况（无冒险）**:
```
周期1: 指令1在F
周期2: 指令1在D, 指令2在F
周期3: 指令1在E, 指令2在D, 指令3在F
周期4: 指令1在M, 指令2在E, 指令3在D, 指令4在F
周期5: 指令1在W, 指令2在M, 指令3在E, 指令4在D, 指令5在F
```

**Load-Use冒险**:
```
周期1: mrmovq在F
周期2: mrmovq在D, addq在F
周期3: mrmovq在E, addq在D (检测到冒险！)
周期4: mrmovq在M, bubble在E, addq仍在D (暂停)
周期5: mrmovq在W, bubble在M, bubble在E, addq在D (继续暂停)
周期6: bubble在W, bubble在M, addq在E (终于可以执行了)
```

**气泡（bubble）**:
- 流水线寄存器面板显示 icode=nop
- 不执行任何操作
- 用于解决冒险

---

## 代码示例

### 示例1: 基础算术
```asm
# 计算 (10 + 5) * 2 - 3 = 27
# Y86没有乘法，用循环加法

irmovq $10, %rax
irmovq $5, %rbx
addq %rbx, %rax       # rax = 15

# 乘以2（加两次）
irmovq $0, %rcx       # result = 0
irmovq $2, %rdx       # counter = 2

mul_loop:
addq %rax, %rcx       # result += 15
irmovq $1, %rbx
subq %rbx, %rdx       # counter--
jne mul_loop          # 继续循环

# 减3
irmovq $3, %rbx
subq %rbx, %rcx       # rcx = 30 - 3 = 27

halt
```

### 示例2: 数组求和
```asm
# sum = arr[0] + arr[1] + arr[2]
# arr在内存0x100

# 初始化数组
irmovq $10, %rax
irmovq $0x100, %rbx
rmmovq %rax, 0(%rbx)    # arr[0] = 10

irmovq $20, %rax
rmmovq %rax, 8(%rbx)    # arr[1] = 20

irmovq $30, %rax
rmmovq %rax, 16(%rbx)   # arr[2] = 30

# 求和
irmovq $0, %rcx         # sum = 0
mrmovq 0(%rbx), %rax
addq %rax, %rcx         # sum += arr[0]

mrmovq 8(%rbx), %rax
addq %rax, %rcx         # sum += arr[1]

mrmovq 16(%rbx), %rax
addq %rax, %rcx         # sum += arr[2]

halt                    # rcx = 60
```

### 示例3: 条件分支（三目运算符）
```asm
# x = (a > b) ? a : b  (求最大值)

irmovq $15, %rax        # a = 15
irmovq $20, %rbx        # b = 20

rrmovq %rax, %rcx       # 备份a
subq %rbx, %rcx         # a - b
jle b_larger            # if a <= b

# a > b 的情况
rrmovq %rax, %rdx       # x = a
jmp done

b_larger:
rrmovq %rbx, %rdx       # x = b

done:
halt                    # rdx = 20
```

### 示例4: 循环（for循环）
```asm
# for (i=0; i<5; i++) sum += i
# sum = 0+1+2+3+4 = 10

irmovq $0, %rax         # i = 0
irmovq $5, %rbx         # limit = 5
irmovq $0, %rcx         # sum = 0
irmovq $1, %rdx         # increment = 1

loop:
# 检查 i < 5
rrmovq %rax, %rsi
subq %rbx, %rsi         # i - limit
jge done                # if i >= limit, exit

# sum += i
addq %rax, %rcx

# i++
addq %rdx, %rax

jmp loop

done:
halt                    # rcx = 10
```

### 示例5: 函数调用（递归风格的循环）
```asm
# 计算1到n的和（使用call/ret模拟递归思想）

irmovq $0x200, %rsp     # 初始化栈
irmovq $5, %rdi         # 参数: n=5
call sum_n              # 调用函数
halt                    # rax = 15

# sum_n函数: 计算1+2+...+n
sum_n:
pushq %rbx              # 保存被调用者保存寄存器
pushq %rcx

irmovq $0, %rax         # result = 0
rrmovq %rdi, %rbx       # counter = n
irmovq $1, %rcx         # decrement = 1

sum_loop:
andq %rbx, %rbx         # check counter
je sum_done
addq %rbx, %rax         # result += counter
subq %rcx, %rbx         # counter--
jmp sum_loop

sum_done:
popq %rcx               # 恢复寄存器
popq %rbx
ret
```

### 示例6: 内存复制
```asm
# 将src的3个元素复制到dst
# src在0x100, dst在0x200

# 初始化src
irmovq $0x100, %rsi     # src
irmovq $11, %rax
rmmovq %rax, 0(%rsi)
irmovq $22, %rax
rmmovq %rax, 8(%rsi)
irmovq $33, %rax
rmmovq %rax, 16(%rsi)

# 复制
irmovq $0x200, %rdi     # dst
irmovq $3, %rcx         # count
irmovq $8, %r8          # 步长
irmovq $1, %r9          # 递减量

copy_loop:
andq %rcx, %rcx
je copy_done

mrmovq 0(%rsi), %rax    # 读取src
rmmovq %rax, 0(%rdi)    # 写入dst

addq %r8, %rsi          # src++
addq %r8, %rdi          # dst++
subq %r9, %rcx          # count--
jmp copy_loop

copy_done:
halt
# 结果: 内存0x200-0x218 = [11, 22, 33]
```

---

## 附录

### A. 文件大小统计
```
总行数: 4767行
HTML: 820行 (17%)
CSS: 799行 (17%)
JavaScript: 3148行 (66%)
文件大小: 约180KB
```

### B. 浏览器兼容性

**必需特性**:
- ES6 Classes
- BigInt (64位整数)
- Map/Set
- 箭头函数
- 模板字符串
- CSS Grid
- CSS Flexbox
- CSS变量

**支持的浏览器**:
- Chrome 67+ ✅
- Firefox 68+ ✅
- Safari 14+ ✅
- Edge 79+ ✅
- IE 任何版本 ❌

### C. 性能特点

**优化措施**:
1. **稀疏内存**: Map存储，只记录非零字节
2. **状态快照**: 完整保存每步状态，支持时间旅行
3. **延迟渲染**: 批量更新DOM
4. **事件委托**: 测试用例列表使用事件委托

**性能数据**（参考）:
- 加载时间: <500ms
- 运行1000条指令: <100ms
- 内存占用: ~50MB（包含所有状态快照）

### D. 快捷键（未实现，但可扩展）

可以通过添加键盘事件实现：
```javascript
document.addEventListener('keydown', (e) => {
  if (e.key === 'F5') runSimulation();      // 运行
  if (e.key === 'F10') stepSimulation();    // 单步
  if (e.key === 'F6') resetSimulation();    // 重置
  if (e.key === 'ArrowRight') {             // 下一步
    timelineSlider.value++;
    timelineSlider.dispatchEvent(new Event('input'));
  }
});
```

### E. 已知限制

1. **不支持的x86-64特性**:
   - 索引寻址（D(B,I,S)）
   - 乘法/除法指令
   - 浮点运算
   - SIMD指令
   - 系统调用

2. **流水线简化**:
   - 无超标量（每周期只发射1条指令）
   - 无乱序执行
   - 无投机执行（除分支预测）
   - 分支预测策略固定（predict-taken）

3. **内存限制**:
   - JavaScript堆限制（通常1-2GB）
   - 建议不要超过1MB内存使用

### F. 扩展建议

**可添加的功能**:
1. **导出/导入**: 导出执行轨迹为JSON
2. **性能分析**: CPI计算、冒险统计
3. **断点调试**: 设置地址断点
4. **反向执行**: 支持回退到前一步
5. **寄存器历史**: 显示寄存器值变化曲线
6. **内存搜索**: 搜索特定值的地址
7. **指令统计**: 各类型指令执行次数
8. **流水线优化**: 用户可选择不同的冒险处理策略

---

## 总结

`index.html`是一个高度集成的Y86-64模拟器，通过约4700行代码实现了：

**核心价值**:
- ✅ 完整的Y86-64指令集支持
- ✅ 双模式执行（顺序+流水线）
- ✅ 实时状态可视化
- ✅ 内置汇编器
- ✅ 丰富的测试用例
- ✅ 零依赖，开箱即用

**适用场景**:
- 计算机系统基础课程教学
- Y86-64指令集学习
- 流水线原理演示
- 汇编编程练习
- 算法可视化

**学习路径**:
1. **初学者**: Overview → Instructions → 运行基础测试
2. **进阶**: Pipeline模式 → 观察冒险 → Y86 vs AT&T对比
3. **高级**: 自定义代码 → 实现算法 → 阅读源码

---

**作者**: 孙崇文、刘家祺
**课程**: 计算机系统基础
**日期**: 2025年
